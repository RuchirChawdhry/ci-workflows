# ScreenOx is the sole source of pixels. ImageMagick only crops/composes its PNGs.
function Get-ScreenOxFrame([string]$ScreenOx, [string]$Handle, [string]$Directory) {
    $value = if ($Handle -match '^0x[0-9a-f]+$') { [Convert]::ToInt64($Handle.Substring(2), 16) } else { [long]$Handle }
    $hex = '0x{0:X}' -f $value
    $folder = Join-Path $Directory ([Guid]::NewGuid().ToString('N'))
    & $ScreenOx capture window $hex --out $folder --format png | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "ScreenOx capture failed for HWND $hex ($LASTEXITCODE)" }
    $manifest = Get-Content -LiteralPath (Join-Path $folder 'manifest.json') -Raw | ConvertFrom-Json
    $images = @($manifest.Images | Where-Object Kind -eq 'window')
    if ($manifest.Mode -ne 'wgc' -or $manifest.TargetHandle -ne $hex -or $images.Count -ne 1) {
        throw "Unexpected ScreenOx window manifest for HWND $hex"
    }
    $path = Join-Path $folder $images[0].File
    & (Join-Path $PSScriptRoot 'verify-image.ps1') -Path $path
    [pscustomobject]@{ Path = $path; Rect = $images[0].Rect }
}

function Save-ScreenOxCrop($Frame, $Bounds, [string]$File) {
    $r = $Frame.Rect
    $left = [Math]::Max([int]$r.X, [int]$Bounds.x)
    $top = [Math]::Max([int]$r.Y, [int]$Bounds.y)
    $right = [Math]::Min(([int]$r.X + [int]$r.Width), ([int]$Bounds.x + [int]$Bounds.width))
    $bottom = [Math]::Min(([int]$r.Y + [int]$r.Height), ([int]$Bounds.y + [int]$Bounds.height))
    if ($right -le $left -or $bottom -le $top) { throw 'UIA element lies outside the captured ScreenOx frame' }
    $geometry = '{0}x{1}+{2}+{3}' -f ($right - $left), ($bottom - $top), ($left - $r.X), ($top - $r.Y)
    & magick $Frame.Path -crop $geometry +repage "PNG:$File" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'ImageMagick could not crop ScreenOx frame' }
    & (Join-Path $PSScriptRoot 'verify-image.ps1') -Path $File
}

function Save-ScreenOxApplication([object[]]$Frames, [string]$File) {
    if ($Frames.Count -eq 0) { throw 'No application frames captured by ScreenOx' }
    if ($Frames.Count -eq 1) {
        Copy-Item -LiteralPath $Frames[0].Path -Destination $File -Force
        return
    }
    $left = ($Frames | ForEach-Object { $_.Rect.X } | Measure-Object -Minimum).Minimum
    $top = ($Frames | ForEach-Object { $_.Rect.Y } | Measure-Object -Minimum).Minimum
    $right = ($Frames | ForEach-Object { $_.Rect.X + $_.Rect.Width } | Measure-Object -Maximum).Maximum
    $bottom = ($Frames | ForEach-Object { $_.Rect.Y + $_.Rect.Height } | Measure-Object -Maximum).Maximum
    $args = @('-size', ('{0}x{1}' -f ($right - $left), ($bottom - $top)), 'xc:none')
    # WinApp enumerates window handles in front-to-back order; composite back-to-front.
    for ($i = $Frames.Count - 1; $i -ge 0; $i--) {
        $frame = $Frames[$i]
        $args += @($frame.Path, '-geometry', ('+{0}+{1}' -f ($frame.Rect.X - $left), ($frame.Rect.Y - $top)), '-compose', 'Over', '-composite')
    }
    & magick @args "PNG:$File" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'ImageMagick could not compose ScreenOx application frames' }
    & (Join-Path $PSScriptRoot 'verify-image.ps1') -Path $File
}

# Menu capture is explicitly opt-in and may require visible popup pixels that
# are not part of a WGC window surface. Never use this path for normal captures.
function Get-ScreenOxMenuFrame([string]$ScreenOx, [uint32]$AppProcessId, [string]$Directory) {
    $foreground = [CentralCiForeground]::GetForegroundWindow()
    [uint32]$owner = 0
    [void][CentralCiForeground]::GetWindowThreadProcessId($foreground, [ref]$owner)
    if ($owner -ne $AppProcessId) { throw 'Refusing visible menu capture: the application does not own the foreground' }
    $folder = Join-Path $Directory ([Guid]::NewGuid().ToString('N'))
    & $ScreenOx capture desktop --monitor all --out $folder --format png | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'ScreenOx visible menu capture failed' }
    if ([CentralCiForeground]::GetForegroundWindow() -ne $foreground) { throw 'Foreground changed during menu capture' }
    $manifest = Get-Content -LiteralPath (Join-Path $folder 'manifest.json') -Raw | ConvertFrom-Json
    $images = @($manifest.Images | Where-Object Kind -eq 'desktop')
    if ($manifest.TargetKind -ne 'desktop' -or $images.Count -ne 1) { throw 'Unexpected ScreenOx desktop manifest' }
    $path = Join-Path $folder $images[0].File
    & (Join-Path $PSScriptRoot 'verify-image.ps1') -Path $path
    [pscustomobject]@{ Path = $path; Rect = $images[0].Rect }
}
