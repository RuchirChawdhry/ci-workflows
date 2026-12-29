param(
    [Parameter(Mandatory)][string]$WinApp,
    [Parameter(Mandatory)][string]$ScreenOx,
    [Parameter(Mandatory)][string]$CaptureDirectory,
    [Parameter(Mandatory)][uint32]$AppProcessId,
    [Parameter(Mandatory)][string]$Output,
    [Parameter(Mandatory)][int]$TreeDepth,
    [Parameter(Mandatory)][int]$MenuDepth,
    [Parameter(Mandatory)][int]$MenuLimit,
    [bool]$CaptureTree,
    [bool]$CaptureMenus,
    [bool]$CaptureControls,
    [int]$ControlLimit = 0,
    [string[]]$ControlSelectors = @()
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'screenox-capture.ps1')
$stem = Join-Path (Split-Path -Parent $Output) (Split-Path -LeafBase $Output)
$app = "$AppProcessId"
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
function Save-EvidenceImage([string]$file, $frame, $bounds) {
    $temp = Join-Path (Split-Path -Parent $file) ('.capture-' + [Guid]::NewGuid().ToString('N') + '.png')
    try {
        Save-ScreenOxCrop $frame $bounds $temp
        Move-Item -LiteralPath $temp -Destination $file -Force
    } finally {
        if (Test-Path -LiteralPath $temp -PathType Leaf) { Remove-Item -LiteralPath $temp -Force }
    }
}

function Get-UnionBounds([object[]]$bounds) {
    $left = ($bounds | ForEach-Object { [int]$_.x } | Measure-Object -Minimum).Minimum
    $top = ($bounds | ForEach-Object { [int]$_.y } | Measure-Object -Minimum).Minimum
    $right = ($bounds | ForEach-Object { [int]$_.x + [int]$_.width } | Measure-Object -Maximum).Maximum
    $bottom = ($bounds | ForEach-Object { [int]$_.y + [int]$_.height } | Measure-Object -Maximum).Maximum
    [pscustomobject]@{ x = $left; y = $top; width = $right - $left; height = $bottom - $top }
}

# Capture each independently addressable visible UIA element; no control-type allowlist.
$controlRecords = [Collections.Generic.List[object]]::new()
$controlCoverage = [pscustomobject]@{ Attempts = 0; Captured = 0; Failed = 0; Skipped = 0; LimitReached = $false; UnmatchedSelectors = @() }
$matchedSelectors = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
$snapshots = [ordered]@{}
$controlsDirectory = "$stem.controls"
$menuDirectory = "$stem.menus"
$treePath = "$stem.tree.json"
function Get-VisibleNodes($snapshot) {
    Get-AllNodes $snapshot | Where-Object {
        $_.Node.selector -and !$_.Node.isOffscreen -and $_.Node.width -gt 0 -and $_.Node.height -gt 0
    }
}
function Get-RelativeImage([string]$path) {
    return [IO.Path]::GetRelativePath((Split-Path -Parent $Output), $path).Replace('\', '/')
}
function Capture-Controls($snapshot, [string]$state, [string[]]$excludeKeys = @(), $menuFrame = $null) {
    $frames = @{}
    $all = @(Get-AllNodes $snapshot)
    foreach ($item in $all) {
        $n = $item.Node
        # Top-level windows already have application-level evidence; all other types are eligible.
        if ($n.type -eq 'Window' -and $item.Level -eq 0) { continue }
        if ($item.Key -cin $excludeKeys) { continue }
        $matches = @($ControlSelectors | Where-Object { $_ -ceq $n.selector -or $_ -ceq $n.automationId })
        if ($ControlSelectors.Count -gt 0 -and $matches.Count -eq 0) { continue }
        foreach ($match in $matches) { [void]$matchedSelectors.Add($match) }
        $record = [ordered]@{
            snapshot = $state; hwnd = $item.Window; selector = $n.selector
            automationId = $n.automationId; type = $n.type; name = $n.name
            bounds = [ordered]@{ x = $n.x; y = $n.y; width = $n.width; height = $n.height }
            status = 'pending'; image = $null; reason = $null
        }
        $controlRecords.Add($record)
        if (!$n.selector -or $n.isOffscreen -or $n.width -le 0 -or $n.height -le 0) {
            $record.status = 'skipped'
            $record.reason = 'No addressable visible nonzero-size element in this state'
            $controlCoverage.Skipped++
            continue
        }
        if (@($all | Where-Object Key -ceq $item.Key).Count -ne 1) {
            $record.status = 'skipped'
            $record.reason = 'Ambiguous window/selector identity'
            $controlCoverage.Skipped++
            continue
        }
        if ($ControlLimit -gt 0 -and $controlCoverage.Attempts -ge $ControlLimit) {
            $record.status = 'skipped'
            $record.reason = 'Control capture limit reached'
            $controlCoverage.Skipped++
            $controlCoverage.LimitReached = $true
            continue
        }
        $controlCoverage.Attempts++
        $file = Join-Path $controlsDirectory ('control-{0:D4}.png' -f $controlCoverage.Attempts)
        try {
            if ($null -ne $menuFrame) {
                $frame = $menuFrame
            } else {
                if (!$frames.ContainsKey($item.Window)) {
                    $frames[$item.Window] = Get-ScreenOxFrame $ScreenOx $item.Window $CaptureDirectory
                }
                $frame = $frames[$item.Window]
            }
            Save-EvidenceImage $file $frame $record.bounds
            $record.image = Get-RelativeImage $file
            $record.status = 'captured'
            $controlCoverage.Captured++
        } catch {
            $record.status = 'failed'
            $record.reason = $_.Exception.Message
            $controlCoverage.Failed++
        }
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
            $entry.tree = $prefix
            $snapshots[$prefix] = $open.Raw
            $imageName = "$prefix.png"
            # Expanded menus can be separate popup surfaces. This opt-in state uses
            # ScreenOx's explicit desktop command, guarded to the app's foreground.
            # Some popup HWNDs are titleless and intentionally excluded from
            # ScreenOx's window query. Use native bounds, not a second WGC capture,
            # since the menu pixels come from the explicit desktop frame.
            $windowBounds = @(foreach ($window in $open.Tree.windows) {
                $h = [string]$window.hwnd
                $value = if ($h -match '^0x[0-9a-f]+$') { [Convert]::ToInt64($h.Substring(2), 16) } else { [long]$h }
                $hwnd = [IntPtr]::new($value)
                [uint32]$owner = 0
                [void][CentralCiForeground]::GetWindowThreadProcessId($hwnd, [ref]$owner)
                if ($owner -ne $AppProcessId -or ![CentralCiForeground]::IsWindowVisible($hwnd)) { continue }
                $r = [CentralCiForeground]::GetCaptureBounds($hwnd)
                if ($r.Right -gt $r.Left -and $r.Bottom -gt $r.Top) {
                    [pscustomobject]@{ x = $r.Left; y = $r.Top; width = $r.Right - $r.Left; height = $r.Bottom - $r.Top }
                }
            })
            if (!$windowBounds.Count) { throw 'No visible application window bounds for menu capture' }
            $bounds = $windowBounds + @($new | ForEach-Object Node)
            $menuFrame = Get-ScreenOxMenuFrame $ScreenOx $AppProcessId $CaptureDirectory
            Save-EvidenceImage (Join-Path $menuDirectory $imageName) $menuFrame (Get-UnionBounds $bounds)
            $entry.applicationImage = Get-RelativeImage (Join-Path $menuDirectory $imageName)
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
                Save-EvidenceImage (Join-Path $menuDirectory $crop) $menuFrame $container.Node
                $entry.menuImages += (Get-RelativeImage (Join-Path $menuDirectory $crop))
            }
            if ($CaptureControls) {
                $previousVisibleKeys = @(Get-VisibleNodes $before | ForEach-Object Key)
                Capture-Controls $open $prefix $previousVisibleKeys $menuFrame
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
                    # Some UIA menu providers return from Collapse before the
                    # popup state has finished updating. Poll before concluding
                    # the menu was left open.
                    $closed = $false
                    $deadline = [DateTime]::UtcNow.AddSeconds(2)
                    do {
                        $check = Read-Tree
                        $expanded = @(Get-VisibleMenus $check | Where-Object {
                            $_.Key -ceq $item.Key -and $_.Node.expandState -eq 'expanded'
                        })
                        if ($expanded.Count -eq 0) { $closed = $true; break }
                        Start-Sleep -Milliseconds 125
                    } while ([DateTime]::UtcNow -lt $deadline)
                    # In classic Notepad, Zoom's submenu can remain open after
                    # ExpandCollapse.Collapse. Escape is the normal UI dismissal.
                    for ($escape = 0; !$closed -and $escape -lt 2; $escape++) {
                        & $WinApp ui send-keys esc -w $item.Window | Out-Host
                        if ($LASTEXITCODE -ne 0) { throw "Escape dismissal failed for menu $label" }
                        Start-Sleep -Milliseconds 200
                        $check = Read-Tree
                        $expanded = @(Get-VisibleMenus $check | Where-Object {
                            $_.Key -ceq $item.Key -and $_.Node.expandState -eq 'expanded'
                        })
                        if ($expanded.Count -eq 0) { $closed = $true }
                    }
                    if (!$closed) { throw "Menu $label remains expanded after UIA collapse and Escape; stopping exploration" }
                }
            }
        }
    }
}

# Keep exactly one JSON export. Preserve the original nested WinApp JSON snapshots
# as validated JSON objects, avoiding PowerShell's ConvertTo-Json depth-100 truncation.
$initialMenuItems = @()
$failure = $null
try {
    foreach ($directory in @(
        if ($CaptureMenus) { $menuDirectory }
        if ($CaptureControls) { $controlsDirectory }
    )) {
        if (Test-Path -Path $directory) {
            throw "Evidence directory already exists: $directory; choose a fresh output stem"
        }
    }
    if ($CaptureMenus) { New-Item -ItemType Directory -Path $menuDirectory -Force | Out-Null }
    if ($CaptureControls) { New-Item -ItemType Directory -Path $controlsDirectory -Force | Out-Null }
    $initial = Read-Tree
    $snapshots['initial'] = $initial.Raw
    if (Test-Truncated $initial) {
        $coverage.TruncatedTree = $true
        Write-Warning 'Accessibility tree is depth-limited; increase tree-depth to explore more'
    }
    if ($CaptureControls) { Capture-Controls $initial 'initial' }
    if ($CaptureMenus) {
        $roots = @(Get-Expandable $initial)
        $initialMenuItems = @(Get-VisibleMenus $initial | ForEach-Object {
            [ordered]@{ name = $_.Node.name; selector = $_.Node.selector; hwnd = $_.Window; expandState = $_.Node.expandState; enabled = $_.Node.isEnabled }
        })
        Explore-Menus $roots @() 1
        if ($coverage.LimitReached -or $coverage.DepthReached -or $coverage.TruncatedTree) {
            Write-Warning 'Menu coverage is bounded or depth-limited; inspect the consolidated JSON'
        }
        if ($roots.Count -eq 0) { Write-Warning 'No visible collapsed expandable UIA menu items were discovered' }
        if (@($records | Where-Object { $_.status -ne 'captured' }).Count) {
            throw 'One or more discovered menu branches could not be captured; see consolidated JSON'
        }
    }
    if ($CaptureControls -and $controlCoverage.Failed -gt 0) {
        Write-Warning 'Some individual control captures failed; see consolidated JSON'
    }
} catch {
    $failure = $_.Exception.Message
    throw
} finally {
    try {
        if ($snapshots.Count -gt 0) {
            $controlCoverage.UnmatchedSelectors = @($ControlSelectors | Where-Object { !$matchedSelectors.Contains($_) })
            if ($controlCoverage.UnmatchedSelectors.Count -gt 0) { Write-Warning 'One or more requested controls were not discovered' }
            $report = [ordered]@{
                schemaVersion = 1; processId = $AppProcessId; applicationImage = Split-Path -Leaf $Output
                treeDepth = $TreeDepth; menuDepth = $MenuDepth; menuLimit = $MenuLimit; controlLimit = $ControlLimit
                requestedTree = $CaptureTree; requestedMenus = $CaptureMenus; requestedControls = $CaptureControls
                controlSelectors = @($ControlSelectors); coverage = $coverage; controlCoverage = $controlCoverage
                initialVisibleMenuItems = $initialMenuItems; menus = @($records.ToArray())
                controls = @($controlRecords.ToArray()); error = $failure
            }
            $metadata = ($report | ConvertTo-Json -Depth 30).TrimEnd()
            $json = [Text.StringBuilder]::new()
            [void]$json.Append($metadata.Substring(0, $metadata.Length - 1))
            [void]$json.Append(', "snapshots": {')
            $separator = ''
            foreach ($key in $snapshots.Keys) {
                [void]$json.Append($separator)
                [void]$json.Append((ConvertTo-Json -InputObject ([string]$key) -Compress))
                [void]$json.Append(':')
                [void]$json.Append($snapshots[$key].Trim())
                $separator = ','
            }
            [void]$json.Append('}}')
            $tempJson = "$treePath.tmp-" + [Guid]::NewGuid().ToString('N')
            try {
                $json.ToString() | Out-File -FilePath $tempJson -Encoding utf8 -NoNewline
                Move-Item -Path $tempJson -Destination $treePath -Force
            } finally {
                if (Test-Path -Path $tempJson -PathType Leaf) { Remove-Item -Path $tempJson -Force }
            }
            "tree-path=$treePath" >> $env:GITHUB_OUTPUT
            if ($CaptureMenus) { "menus-path=$menuDirectory" >> $env:GITHUB_OUTPUT }
            if ($CaptureControls) { "controls-path=$controlsDirectory" >> $env:GITHUB_OUTPUT }
        }
    } finally {
        if ($ownsWorkflow) {
            try { & $WinApp ui yield | Out-Host }
            finally { $env:WINAPP_UI_WORKFLOW_ID = $previousWorkflow }
        }
    }
}
