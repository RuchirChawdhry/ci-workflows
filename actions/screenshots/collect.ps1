$ErrorActionPreference = 'Stop'
$files = @(Get-ChildItem -LiteralPath $env:STAGING -Recurse -File -Filter '*.png')
if (!$files.Count) { throw 'Screenshot command produced no PNGs in SCREENSHOT_DIR' }
# Validate the entire new set before copying any images.
foreach ($file in $files) {
    if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Screenshot cannot be a link: $file" }
    & (Join-Path $PSScriptRoot '../capture-screenshot/verify-image.ps1') -Path $file.FullName
}
foreach ($file in $files) {
    $relative = [IO.Path]::GetRelativePath($env:STAGING, $file.FullName)
    $target = Join-Path $env:DESTINATION $relative
    # Check all existing ancestors (including nested folders from the scenario).
    $current = $env:DESTINATION
    foreach ($part in ($relative -split '[/\\]')) {
        $current = Join-Path $current $part
        if (Test-Path -LiteralPath $current) {
            $item = Get-Item -LiteralPath $current -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Unsafe screenshot path: $current" }
        }
    }
    if (Test-Path -LiteralPath $target -PathType Container) { throw "PNG destination is a directory: $target" }
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath $file.FullName -Destination $target -Force
}
"Copied $($files.Count) validated PNGs to $env:DESTINATION" >> $env:GITHUB_STEP_SUMMARY
