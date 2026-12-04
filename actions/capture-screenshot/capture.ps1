$ErrorActionPreference = 'Stop'

# Validate optional inputs before touching the application.
if ($env:CAPTURE_MODE -cnotin @('foreground', 'application')) { throw 'capture-mode must be foreground or application' }
foreach ($flag in @($env:CAPTURE_TREE, $env:CAPTURE_MENUS, $env:CAPTURE_CONTROLS)) {
    if ($flag -cnotin @('true', 'false')) { throw 'capture-tree, capture-menus and capture-controls must be true or false' }
}
function Read-BoundedInteger([string]$value, [int]$maximum, [string]$name) {
    $parsed = 0
    if (![int]::TryParse($value, [ref]$parsed) -or $parsed -lt 1 -or $parsed -gt $maximum) {
        throw "$name must be an integer from 1 to $maximum"
    }
    return $parsed
}
$treeDepth = Read-BoundedInteger $env:TREE_DEPTH 100 'tree-depth'
$menuDepth = Read-BoundedInteger $env:MENU_DEPTH 10 'menu-depth'
$menuLimit = Read-BoundedInteger $env:MENU_LIMIT 100 'menu-limit'
$controlLimit = if ($env:CONTROL_LIMIT -ceq '0') { 0 } else { Read-BoundedInteger $env:CONTROL_LIMIT 5000 'control-limit' }
$controlSelectors = @($env:CONTROL_SELECTORS -split '\r?\n' | ForEach-Object { $_.Trim() } | Where-Object { $_ } | Select-Object -Unique)

# Resolve the destination before observing focus; avoid publishing a stale image on failure.
if ([string]::IsNullOrWhiteSpace($env:CAPTURE_OUTPUT) -or $env:CAPTURE_OUTPUT -match '[\r\n]') {
    throw 'output must be a nonempty PNG path without line breaks'
}
$output = [IO.Path]::GetFullPath($env:CAPTURE_OUTPUT, $env:GITHUB_WORKSPACE)
if ([IO.Path]::GetExtension($output) -ine '.png') { throw 'output must end in .png' }
$parent = [IO.Path]::GetDirectoryName($output)
[IO.Directory]::CreateDirectory($parent) | Out-Null
if ([IO.Directory]::Exists($output)) { throw 'output is an existing directory' }
$temporary = Join-Path $parent ('.winapp-' + [Guid]::NewGuid().ToString('N') + '.png')
$winapp = (Get-Command winapp -CommandType Application -ErrorAction Stop).Source

Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class CentralCiForeground {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint processId);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int maxCount);
}
'@

try {
    $hwnd = [CentralCiForeground]::GetForegroundWindow()
    if ($hwnd -eq [IntPtr]::Zero -or
        ![CentralCiForeground]::IsWindowVisible($hwnd) -or
        [CentralCiForeground]::IsIconic($hwnd)) {
        throw 'No visible foreground window; an unlocked interactive desktop is required'
    }
    $buffer = [Text.StringBuilder]::new(32768)
    [void][CentralCiForeground]::GetWindowText($hwnd, $buffer, $buffer.Capacity)
    $title = $buffer.ToString()
    if ($env:EXPECTED_TITLE -and $title -cne $env:EXPECTED_TITLE) {
        throw 'Foreground window title does not match expected-title; no screenshot captured'
    }
    if ([CentralCiForeground]::GetForegroundWindow() -ne $hwnd) {
        throw 'Foreground changed before capture; no screenshot captured'
    }
    $handle = $hwnd.ToInt64().ToString([Globalization.CultureInfo]::InvariantCulture)
    [uint32]$appProcessId = 0
    [void][CentralCiForeground]::GetWindowThreadProcessId($hwnd, [ref]$appProcessId)
    if ($appProcessId -eq 0) { throw 'Could not resolve the foreground application process' }
    if ($env:CAPTURE_MODE -ceq 'application') {
        & $winapp ui screenshot -a "$appProcessId" --output $temporary
    } else {
        & $winapp ui screenshot -w $handle --capture-screen --output $temporary
    }
    if ($LASTEXITCODE -ne 0) { throw "WinApp screenshot failed (exit $LASTEXITCODE)" }
    if (![IO.File]::Exists($temporary)) { throw 'WinApp did not produce a PNG' }

    # Decode the actual image, rather than accepting a filename or an old artifact.
    Add-Type -AssemblyName System.Drawing
    $image = [Drawing.Image]::FromFile($temporary)
    try {
        if ($image.RawFormat.Guid -ne [Drawing.Imaging.ImageFormat]::Png.Guid -or
            $image.Width -le 0 -or $image.Height -le 0) { throw 'Invalid PNG screenshot' }
        Write-Host "Captured window $handle ($($image.Width)x$($image.Height))"
    } finally {
        $image.Dispose()
    }
    [IO.File]::Move($temporary, $output, $true)
    "path=$output" >> $env:GITHUB_OUTPUT
    "hwnd=$handle" >> $env:GITHUB_OUTPUT
    if ($env:CAPTURE_TREE -ceq 'true' -or $env:CAPTURE_MENUS -ceq 'true' -or $env:CAPTURE_CONTROLS -ceq 'true') {
        & (Join-Path $PSScriptRoot 'capture-details.ps1') -WinApp $winapp -AppProcessId $appProcessId -Output $output -TreeDepth $treeDepth -MenuDepth $menuDepth -MenuLimit $menuLimit -CaptureTree ($env:CAPTURE_TREE -ceq 'true') -CaptureMenus ($env:CAPTURE_MENUS -ceq 'true') -CaptureControls ($env:CAPTURE_CONTROLS -ceq 'true') -ControlLimit $controlLimit -ControlSelectors $controlSelectors
    }
} finally {
    if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
}
