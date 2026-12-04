param(
    [Parameter(Mandatory)][string]$WinApp,
    [Parameter(Mandatory)][uint32]$AppProcessId,
    [Parameter(Mandatory)][string]$Output,
    [Parameter(Mandatory)][int]$TreeDepth,
    [Parameter(Mandatory)][int]$MenuDepth,
    [Parameter(Mandatory)][int]$MenuLimit,
    [bool]$CaptureTree,
    [bool]$CaptureMenus
)
$ErrorActionPreference = 'Stop'
$stem = [IO.Path]::ChangeExtension($Output, $null)
$app = "$AppProcessId"
$utf8 = [Text.UTF8Encoding]::new($false)
$previousWorkflow = $env:WINAPP_UI_WORKFLOW_ID
$ownsWorkflow = [string]::IsNullOrWhiteSpace($previousWorkflow)
if ($ownsWorkflow) { $env:WINAPP_UI_WORKFLOW_ID = 'central-ci-screenshot-' + [Guid]::NewGuid().ToString('N') }

# Read one coherent UIA snapshot without filtering disabled or offscreen elements.
function Read-Tree {
    $raw = (& $WinApp ui inspect -a $app --depth $TreeDepth --json | Out-String)
    if ($LASTEXITCODE -ne 0) { throw "WinApp inspect failed (exit $LASTEXITCODE)" }
    $tree = ConvertFrom-Json -InputObject $raw -Depth 200
    if (@($tree.windows).Count -eq 0 -or !$tree.windows[0]) { throw 'No application windows in accessibility snapshot' }
    return [pscustomobject]@{ Raw = $raw; Tree = $tree }
}

# Flatten nested WinApp elements while retaining their owning HWND and hierarchy.
function Get-Nodes($nodes, [string]$window, [int]$level = 0) {
    foreach ($node in @($nodes)) {
        if ($null -eq $node) { continue }
        [pscustomobject]@{
            Key = "$window/$($node.selector)"
            Window = $window
            Level = $level
            Node = $node
        }
        if ($node.children) { Get-Nodes $node.children $window ($level + 1) }
    }
}
function Get-AllNodes($snapshot) {
    foreach ($window in $snapshot.Tree.windows) {
        Get-Nodes $window.elements ([string]$window.hwnd)
    }
}
function Get-VisibleMenus($snapshot) {
    Get-AllNodes $snapshot | Where-Object {
        $_.Node.type -eq 'MenuItem' -and $_.Node.selector -and
        !$_.Node.isOffscreen -and $_.Node.width -gt 0 -and $_.Node.height -gt 0
    }
}
function Get-Expandable($snapshot) {
    Get-VisibleMenus $snapshot | Where-Object { $_.Node.isEnabled -and $_.Node.expandState -eq 'collapsed' }
}
function Test-Truncated($snapshot) {
    return [bool](@(Get-AllNodes $snapshot | Where-Object { $_.Node.hasMoreChildren -eq $true }).Count)
}

# A successful image must decode as PNG. Do not leave a partial artifact on error.
function Save-MenuImage([string]$file, [string[]]$target) {
    $temp = Join-Path ([IO.Path]::GetDirectoryName($file)) ('.capture-' + [Guid]::NewGuid().ToString('N') + '.png')
    try {
        & $WinApp ui screenshot @target --output $temp
        if ($LASTEXITCODE -ne 0) { throw "WinApp menu screenshot failed (exit $LASTEXITCODE)" }
        Add-Type -AssemblyName System.Drawing
        $image = [Drawing.Image]::FromFile($temp)
        try {
            if ($image.RawFormat.Guid -ne [Drawing.Imaging.ImageFormat]::Png.Guid -or $image.Width -le 0 -or $image.Height -le 0) {
                throw 'Invalid menu screenshot PNG'
            }
        } finally { $image.Dispose() }
        [IO.File]::Move($temp, $file, $true)
    } finally {
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
    }
}

# Explore only explicitly expandable MenuItems; never invoke leaf commands.
# After opening a branch, rescan for newly visible submenus, then collapse it.
$records = [Collections.Generic.List[object]]::new()
$coverage = [pscustomobject]@{ TruncatedTree = $false; LimitReached = $false; DepthReached = $false; Attempts = 0 }
function Explore-Menus([object[]]$candidates, [string[]]$ancestors, [int]$level) {
    foreach ($candidate in $candidates) {
        if ($coverage.Attempts -ge $MenuLimit) { $coverage.LimitReached = $true; return }
        if ($level -gt $MenuDepth) { $coverage.DepthReached = $true; return }
        $coverage.Attempts++
        $sequence = $coverage.Attempts
        $before = Read-Tree
        if (Test-Truncated $before) { $coverage.TruncatedTree = $true }
        $current = @(Get-Expandable $before | Where-Object Key -ceq $candidate.Key)
        $label = if ($candidate.Node.name) { [string]$candidate.Node.name } else { [string]$candidate.Node.selector }
        $entry = [ordered]@{
            index = $sequence; menuPath = @($ancestors) + @($label)
            selector = $candidate.Node.selector; hwnd = $candidate.Window
            status = 'pending'; applicationImage = $null; menuImages = @(); tree = $null; error = $null
        }
        $records.Add($entry)
        if ($current.Count -ne 1) {
            $entry.status = 'unavailable'
            $entry.error = 'Menu is no longer uniquely visible and collapsed'
            continue
        }
        $item = $current[0]
        $previousKeys = @(Get-VisibleMenus $before | ForEach-Object Key)
        $expandAttempted = $false
        try {
            $expandAttempted = $true
            & $WinApp ui invoke $item.Node.selector -w $item.Window --action expand
            if ($LASTEXITCODE -ne 0) { throw "Expand failed (exit $LASTEXITCODE)" }
            # Wait for a changed UIA state, not an arbitrary fixed animation delay.
            $deadline = [DateTime]::UtcNow.AddSeconds(5)
            do {
                $open = Read-Tree
                $visible = @(Get-VisibleMenus $open)
                $new = @($visible | Where-Object { $_.Key -cnotin $previousKeys })
                $expanded = @($visible | Where-Object { $_.Key -ceq $item.Key -and $_.Node.expandState -eq 'expanded' })
                if ($expanded.Count -gt 0 -and $new.Count -gt 0) { break }
                if ([DateTime]::UtcNow -ge $deadline) { throw 'Could not verify expanded menu and newly visible menu items' }
                Start-Sleep -Milliseconds 150
            } while ($true)
            if (Test-Truncated $open) { $coverage.TruncatedTree = $true }
            $prefix = 'menu-{0:D3}' -f $sequence
            $entry.tree = "$prefix.json"
            [IO.File]::WriteAllText((Join-Path $menuDirectory $entry.tree), $open.Raw, $utf8)
            $imageName = "$prefix.png"
            Save-MenuImage (Join-Path $menuDirectory $imageName) @('-a', $app)
            $entry.applicationImage = $imageName
            # Capture the exposed Menu container itself as well, including popup bounds,
            # when a newly visible menu container can be identified in the snapshot.
            $oldContainers = @(Get-AllNodes $before | Where-Object {
                $_.Node.type -eq 'Menu' -and !$_.Node.isOffscreen -and $_.Node.width -gt 0
            } | ForEach-Object Key)
            $containers = @(Get-AllNodes $open | Where-Object {
                $_.Node.type -eq 'Menu' -and $_.Node.selector -and !$_.Node.isOffscreen -and
                $_.Node.width -gt 0 -and $_.Node.height -gt 0 -and $_.Key -cnotin $oldContainers
            })
            $cropNumber = 0
            foreach ($container in $containers) {
                $cropNumber++
                $crop = "$prefix-popup-$cropNumber.png"
                Save-MenuImage (Join-Path $menuDirectory $crop) @([string]$container.Node.selector, '-w', $container.Window)
                $entry.menuImages += $crop
            }
            $entry.status = 'captured'
            $children = @($new | Where-Object { $_.Node.isEnabled -and $_.Node.expandState -eq 'collapsed' })
            if ($children.Count -gt 0) { Explore-Menus $children (@($ancestors) + @($label)) ($level + 1) }
        } catch {
            $entry.status = 'failed'
            $entry.error = $_.Exception.Message
        } finally {
            if ($expandAttempted) {
                # Do not click or press Enter: only use the exact menu's collapse pattern.
                $after = Read-Tree
                $stillOpen = @(Get-VisibleMenus $after | Where-Object {
                    $_.Key -ceq $item.Key -and $_.Node.expandState -eq 'expanded'
                })
                if ($stillOpen.Count -gt 0) {
                    & $WinApp ui invoke $item.Node.selector -w $item.Window --action collapse
                    if ($LASTEXITCODE -ne 0) { throw "Unable to collapse menu $label; stopping menu exploration" }
                    $check = Read-Tree
                    if (@(Get-VisibleMenus $check | Where-Object {
                        $_.Key -ceq $item.Key -and $_.Node.expandState -eq 'expanded'
                    }).Count) { throw "Menu $label remains expanded; stopping exploration" }
                }
            }
        }
    }
}

try {
    $initial = Read-Tree
    if (Test-Truncated $initial) {
        $coverage.TruncatedTree = $true
        Write-Warning 'Accessibility tree is depth-limited; increase tree-depth to explore more'
    }
    if ($CaptureTree) {
        $treePath = "$stem.tree.json"
        $treeTextPath = "$stem.tree.txt"
        [IO.File]::WriteAllText($treePath, $initial.Raw, $utf8)
        $lines = [Collections.Generic.List[string]]::new()
        foreach ($window in $initial.Tree.windows) {
            $lines.Add("Window $($window.hwnd): $($window.title)")
            foreach ($item in @(Get-Nodes $window.elements ([string]$window.hwnd))) {
                $n = $item.Node
                $indent = '  ' * ($item.Level + 1)
                $flags = if ($n.hasMoreChildren) { ' [more children]' } else { '' }
                $lines.Add("$indent$($n.type) $($n.name) [$($n.selector)]$flags")
            }
        }
        [IO.File]::WriteAllLines($treeTextPath, $lines, $utf8)
        "tree-path=$treePath" >> $env:GITHUB_OUTPUT
        "tree-text-path=$treeTextPath" >> $env:GITHUB_OUTPUT
    }
    if ($CaptureMenus) {
        $menuDirectory = "$stem.menus"
        if ([IO.Directory]::Exists($menuDirectory) -or [IO.File]::Exists($menuDirectory)) {
            throw 'Menu evidence directory already exists; choose a new output path or remove old evidence'
        }
        [IO.Directory]::CreateDirectory($menuDirectory) | Out-Null
        $manifest = Join-Path $menuDirectory 'manifest.json'
        $roots = @(Get-Expandable $initial)
        $initialMenuItems = @(Get-VisibleMenus $initial | ForEach-Object {
            [ordered]@{ name = $_.Node.name; selector = $_.Node.selector; hwnd = $_.Window; expandState = $_.Node.expandState; enabled = $_.Node.isEnabled }
        })
        try {
            Explore-Menus $roots @() 1
        } finally {
            $report = [ordered]@{
                processId = $AppProcessId; treeDepth = $TreeDepth; menuDepth = $MenuDepth; menuLimit = $MenuLimit
                coverage = $coverage; initialVisibleMenuItems = $initialMenuItems; menus = @($records.ToArray())
            }
            [IO.File]::WriteAllText($manifest, ($report | ConvertTo-Json -Depth 30), $utf8)
            "menus-path=$menuDirectory" >> $env:GITHUB_OUTPUT
            "menu-manifest=$manifest" >> $env:GITHUB_OUTPUT
        }
        if ($coverage.LimitReached -or $coverage.DepthReached -or $coverage.TruncatedTree) {
            Write-Warning 'Menu coverage is bounded or depth-limited; inspect manifest.json'
        }
        if (@($records | Where-Object { $_.status -ne 'captured' }).Count) {
            throw 'One or more discovered menu branches could not be captured; see manifest.json'
        }
        if ($roots.Count -eq 0) { Write-Warning 'No visible collapsed expandable UIA menu items were discovered' }
    }
} finally {
    if ($ownsWorkflow) {
        & $WinApp ui yield | Out-Host
        $env:WINAPP_UI_WORKFLOW_ID = $previousWorkflow
    }
}
