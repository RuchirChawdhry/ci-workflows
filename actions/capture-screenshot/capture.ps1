$ErrorActionPreference = 'Stop'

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
    & $winapp ui screenshot -w $handle --capture-screen --output $temporary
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
} finally {
    if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
}
