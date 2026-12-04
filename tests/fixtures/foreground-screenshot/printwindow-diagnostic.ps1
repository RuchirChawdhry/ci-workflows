$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class CiPrintWindowDiag {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hwnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
}
'@
$hwnd = [IntPtr]::new([long]$env:FIXTURE_HWND)
$rect = [CiPrintWindowDiag+RECT]::new()
if (![CiPrintWindowDiag]::GetWindowRect($hwnd, [ref]$rect)) { throw 'GetWindowRect failed' }
$width = $rect.Right - $rect.Left
$height = $rect.Bottom - $rect.Top
if ($width -lt 100 -or $height -lt 100) { throw "Invalid window geometry $width x $height" }
$bmp = [Drawing.Bitmap]::new($width, $height)
try {
    $graphics = [Drawing.Graphics]::FromImage($bmp)
    try {
        $dc = $graphics.GetHdc()
        try {
            $ok = [CiPrintWindowDiag]::PrintWindow($hwnd, $dc, 2)
        } finally { $graphics.ReleaseHdc($dc) }
    } finally { $graphics.Dispose() }
    $color = $bmp.GetPixel([int]($width / 2), [int]($height / 2))
    Write-Host "PrintWindow flag=2 returned $ok; center pixel=$color, dimensions=$width x $height"
    $path = Join-Path $env:GITHUB_WORKSPACE 'screenshots/printwindow-diagnostic.png'
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($path)) | Out-Null
    $bmp.Save($path, [Drawing.Imaging.ImageFormat]::Png)
    if (!$ok -or $color.G -lt 120 -or $color.B -lt 140 -or $color.R -gt 60) {
        Write-Warning "PrintWindow fallback failed pixel validation; not suitable for production"
    }
} finally { $bmp.Dispose() }
