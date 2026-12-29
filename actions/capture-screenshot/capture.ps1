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
if ((Split-Path -Leaf $output) -notlike '*.png') { throw 'output must end in .png' }
$parent = Split-Path -Parent $output
New-Item -ItemType Directory -Path $parent -Force | Out-Null
if (Test-Path -Path $output -PathType Container) { throw 'output is an existing directory' }
$temporary = Join-Path $parent ('.screenox-' + [Guid]::NewGuid().ToString('N') + '.png')
$screenox = (Get-Command screenox -CommandType Application -ErrorAction Stop).Source
$needsDetails = $env:CAPTURE_TREE -ceq 'true' -or $env:CAPTURE_MENUS -ceq 'true' -or $env:CAPTURE_CONTROLS -ceq 'true'
$winapp = if ($needsDetails -or $env:CAPTURE_MODE -ceq 'application') { (Get-Command winapp -CommandType Application -ErrorAction Stop).Source }
$captureDirectory = Join-Path $env:RUNNER_TEMP ('central-screenox-capture-' + [Guid]::NewGuid().ToString('N'))
. (Join-Path $PSScriptRoot 'screenox-capture.ps1')

Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class CentralCiForeground {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out RECT rect, int size);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hwnd, out RECT rect);
    public static RECT GetCaptureBounds(IntPtr hwnd) {
        RECT rect;
        if (DwmGetWindowAttribute(hwnd, 9, out rect, Marshal.SizeOf<RECT>()) == 0
            && rect.Right > rect.Left && rect.Bottom > rect.Top) return rect;
        if (!GetWindowRect(hwnd, out rect)) throw new InvalidOperationException("Cannot resolve HWND bounds");
        return rect;
    }
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint processId);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int maxCount);
}
'@

try {
    # Hosted CI may launch a GUI in a different desktop context. Explicit HWND
    # capture uses ScreenOx's WGC path (no foreground requirement).
    $explicitHwnd = ![string]::IsNullOrWhiteSpace($env:TARGET_HWND)
    $explicitPid = ![string]::IsNullOrWhiteSpace($env:TARGET_PID)
    if ($explicitHwnd -and $env:TARGET_HWND -notmatch '^[1-9][0-9]{0,18}$') { throw 'window-hwnd must be a positive decimal window handle' }
    if ($explicitPid -and $env:TARGET_PID -notmatch '^[1-9][0-9]{0,9}$') { throw 'app-pid must be a positive decimal process ID' }
    $appProcessId = [uint32]0
    $handle = ''
    if ($explicitPid) {
        $appProcessId = [uint32]::Parse($env:TARGET_PID, [Globalization.CultureInfo]::InvariantCulture)
        Get-Process -Id ([int]$appProcessId) -ErrorAction Stop | Out-Null
    }
    if ($explicitHwnd) {
        $rawHandle = [long]::Parse($env:TARGET_HWND, [Globalization.CultureInfo]::InvariantCulture)
        $hwnd = [IntPtr]::new($rawHandle)
        $handle = $rawHandle.ToString([Globalization.CultureInfo]::InvariantCulture)
    } elseif (!$explicitPid) {
        $hwnd = [CentralCiForeground]::GetForegroundWindow()
        if ($hwnd -eq [IntPtr]::Zero -or
            ![CentralCiForeground]::IsWindowVisible($hwnd) -or
            [CentralCiForeground]::IsIconic($hwnd)) {
            throw 'No visible foreground window in this runner desktop. For hosted CI, supply window-hwnd (and optionally app-pid) or run in an unlocked interactive desktop session.'
        }
        $handle = $hwnd.ToInt64().ToString([Globalization.CultureInfo]::InvariantCulture)
    } else {
        $hwnd = [IntPtr]::Zero
        if ($env:CAPTURE_MODE -ne 'application') { throw 'app-pid without window-hwnd requires capture-mode: application' }
    }
    if ($hwnd -ne [IntPtr]::Zero) {
        $buffer = [Text.StringBuilder]::new(32768)
        [void][CentralCiForeground]::GetWindowText($hwnd, $buffer, $buffer.Capacity)
        $title = $buffer.ToString()
        if ($env:EXPECTED_TITLE -and $title -cne $env:EXPECTED_TITLE) {
            throw "Window title guard failed (observed: '$title'); refusing to capture"
        }
        [uint32]$ownerPid = 0
        [void][CentralCiForeground]::GetWindowThreadProcessId($hwnd, [ref]$ownerPid)
        if ($ownerPid -eq 0) { throw 'Cannot resolve window owner; target HWND may be inaccessible from this desktop' }
        if ($explicitPid -and $ownerPid -ne $appProcessId) { throw 'window-hwnd does not belong to app-pid' }
        $appProcessId = $ownerPid
    } elseif ($env:EXPECTED_TITLE) {
        # WinApp UIA inspection lets PID-scoped jobs validate the intended app.
        $rawStatus = (& $winapp ui inspect -a "$appProcessId" --depth 1 --json | Out-String)
        if ($LASTEXITCODE -ne 0) { throw 'WinApp could not inspect the requested application process' }
        $status = $rawStatus | ConvertFrom-Json -Depth 100
        if (!@($status.windows | Where-Object { $_.title -ceq $env:EXPECTED_TITLE }).Count) {
            throw 'Requested app-pid does not expose a window matching expected-title'
        }
    }
    if (!$explicitHwnd -and !$explicitPid -and [CentralCiForeground]::GetForegroundWindow() -ne $hwnd) {
        throw 'Foreground changed before capture; no screenshot captured'
    }
    if ($env:CAPTURE_MODE -ceq 'application') {
        $raw = (& $winapp ui inspect -a "$appProcessId" --depth 1 --json | Out-String)
        if ($LASTEXITCODE -ne 0) { throw 'WinApp application window discovery failed' }
        $windows = @((ConvertFrom-Json -InputObject $raw -Depth 100).windows | Where-Object { $_.hwnd })
        if (!$windows.Count) { throw 'No application HWNDs discovered' }
        $frames = @(foreach ($window in $windows) { Get-ScreenOxFrame $screenox ([string]$window.hwnd) $captureDirectory })
        Save-ScreenOxApplication $frames $temporary
    } else {
        $frame = Get-ScreenOxFrame $screenox $handle $captureDirectory
        Copy-Item -LiteralPath $frame.Path -Destination $temporary -Force
    }
    if (!(Test-Path -LiteralPath $temporary -PathType Leaf)) { throw 'ScreenOx did not produce a PNG' }

    & (Join-Path $PSScriptRoot 'verify-image.ps1') -Path $temporary
    Move-Item -Path $temporary -Destination $output -Force
    "path=$output" >> $env:GITHUB_OUTPUT
    "hwnd=$handle" >> $env:GITHUB_OUTPUT
    if ($needsDetails) {
        & (Join-Path $PSScriptRoot 'capture-details.ps1') -WinApp $winapp -ScreenOx $screenox -CaptureDirectory $captureDirectory -AppProcessId $appProcessId -Output $output -TreeDepth $treeDepth -MenuDepth $menuDepth -MenuLimit $menuLimit -CaptureTree ($env:CAPTURE_TREE -ceq 'true') -CaptureMenus ($env:CAPTURE_MENUS -ceq 'true') -CaptureControls ($env:CAPTURE_CONTROLS -ceq 'true') -ControlLimit $controlLimit -ControlSelectors $controlSelectors
    }
} finally {
    if (Test-Path -LiteralPath $captureDirectory) { Remove-Item -LiteralPath $captureDirectory -Recurse -Force }
    if (Test-Path -Path $temporary -PathType Leaf) { Remove-Item -Path $temporary -Force }
}
