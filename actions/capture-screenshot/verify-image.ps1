param(
    [Parameter(Mandatory)][string]$Path,
    [switch]$RequireNonUniform
)
$ErrorActionPreference = 'Stop'
$magick = (Get-Command magick -CommandType Application -ErrorAction Stop).Source
if (!(Test-Path -Path $Path -PathType Leaf)) { throw "Screenshot missing: $Path" }
$absolute = (Resolve-Path $Path).Path

# Let ImageMagick decode and analyze the image: no custom pixel sampling.
$format = (& $magick identify -format '%m %w %h' $absolute | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $format -notmatch '^PNG ([0-9]+) ([0-9]+)$') {
    throw "ImageMagick cannot identify a PNG screenshot: $absolute"
}
$width = [int]$Matches[1]
$height = [int]$Matches[2]
if ($width -le 0 -or $height -le 0) { throw "Invalid PNG dimensions: $absolute" }

$alpha = (& $magick $absolute -alpha set -format '%[fx:mean.a]' info: | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw "ImageMagick could not analyze PNG alpha: $absolute" }
$meanAlpha = 0.0
if (![double]::TryParse($alpha, [Globalization.NumberStyles]::Float,
    [Globalization.CultureInfo]::InvariantCulture, [ref]$meanAlpha)) {
    throw "Unexpected ImageMagick alpha statistic: $alpha"
}
if ($meanAlpha -le 0) { throw "Screenshot is fully transparent: $absolute" }

if ($RequireNonUniform) {
    # Only smoke tests require non-uniformity. Real single-color controls are valid.
    $colorsText = (& $magick $absolute -background black -alpha remove -alpha off -format '%k' info: | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $colorsText -notmatch '^[0-9]+$') {
        throw "ImageMagick could not report visible color count: $absolute"
    }
    $colors = [long]::Parse($colorsText, [Globalization.CultureInfo]::InvariantCulture)
    if ($colors -lt 2) { throw "No non-uniform visible UI in screenshot: $absolute" }
    Write-Host "ImageMagick verified $width x $height PNG with $colors visible colors: $absolute"
} else {
    Write-Host "ImageMagick verified $width x $height PNG (mean alpha $alpha): $absolute"
}
