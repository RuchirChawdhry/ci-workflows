[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $BuildTarget,
    [Parameter(Mandatory)] [string] $TestProjects,
    [string] $PackProjects = '',
    [Parameter(Mandatory)] [string] $TestResults,
    [Parameter(Mandatory)] [string] $PackageOutput,
    [switch] $AllowEmptyTests,
    [switch] $StableTagRelease
)

$ErrorActionPreference = 'Stop'
$version = '0.0.0-ci'
if ($StableTagRelease) {
    if ($env:GITHUB_REF_TYPE -ne 'tag' -or $env:GITHUB_REF_NAME -cnotmatch '^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$') {
        throw 'Release packaging requires a stable tag such as v1.0.0.'
    }
    $version = $env:GITHUB_REF_NAME.Substring(1)
}

function Get-ProjectPaths([string] $List) {
    foreach ($line in ($List -split '\r?\n')) {
        $path = $line.Trim()
        if (-not $path) { continue }
        $item = Get-Item -LiteralPath $path
        if ($item.PSIsContainer -or $item.Extension -ne '.csproj') { throw "Not a C# project: $path" }
        $item.FullName
    }
}

function Invoke-Dotnet {
    & dotnet @args
    if ($LASTEXITCODE -ne 0) { throw "dotnet $($args[0]) failed with exit code $LASTEXITCODE." }
}

$target = Get-Item -LiteralPath $BuildTarget
if ($target.PSIsContainer -or $target.Extension -notin '.sln', '.slnx', '.csproj') {
    throw "Not a solution or project: $BuildTarget"
}
$tests = @(Get-ProjectPaths $TestProjects | Select-Object -Unique)
$packs = @(Get-ProjectPaths $PackProjects | Select-Object -Unique)
if ($tests.Count -eq 0) { throw 'At least one test project is required.' }
if ($StableTagRelease -and $packs.Count -eq 0) { throw 'Release packaging requires at least one pack project.' }

New-Item -ItemType Directory -Force -Path $TestResults, $PackageOutput | Out-Null
$buildArgs = @()
if ($StableTagRelease) { $buildArgs += "-p:Version=$version" }
Invoke-Dotnet build $target.FullName -c Release --nologo @buildArgs

$empty = @()
for ($index = 0; $index -lt $tests.Count; $index++) {
    $project = $tests[$index]
    $name = [IO.Path]::GetFileNameWithoutExtension($project)
    $reportDir = Join-Path $TestResults "$index-$name"
    New-Item -ItemType Directory -Path $reportDir | Out-Null
    Invoke-Dotnet test $project -c Release --no-build --no-restore --logger 'trx;LogFilePrefix=results' --results-directory $reportDir
    $reports = @(Get-ChildItem -LiteralPath $reportDir -File -Filter '*.trx')
    if ($reports.Count -eq 0) { throw "$name did not produce a TRX report." }
    foreach ($report in $reports) {
        $xml = [xml](Get-Content -LiteralPath $report.FullName -Raw)
        $counters = $xml.TestRun.ResultSummary.Counters
        if (-not $counters) { throw "$name produced an invalid TRX report." }
        if ([int]$counters.passed -lt 1) {
            $empty += $name
            Write-Warning "$name reported zero passing tests."
        }
    }
}
if ($empty.Count -gt 0 -and ($StableTagRelease -or -not $AllowEmptyTests)) {
    throw "Passing tests are required in each suite: $($empty -join ', ')."
}

$hashes = for ($index = 0; $index -lt $packs.Count; $index++) {
    $staging = Join-Path $PackageOutput "project-$index"
    Invoke-Dotnet pack $packs[$index] -c Release --no-build --no-restore -o $staging "-p:PackageVersion=$version" @buildArgs | Out-Host
    $files = @(Get-ChildItem -LiteralPath $staging -File -Filter '*.nupkg')
    if ($files.Count -ne 1) { throw "Expected one NuGet package from $($packs[$index])." }
    $file = $files[0]
    $destination = Join-Path $PackageOutput $file.Name
    if (Test-Path -LiteralPath $destination) { throw "Duplicate package: $($file.Name)" }
    Move-Item -LiteralPath $file.FullName -Destination $destination
    "$((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant())  $($file.Name)"
}
if ($packs.Count -gt 0) {
    $hashes | Sort-Object | Set-Content -LiteralPath (Join-Path $PackageOutput 'SHA256SUMS.txt') -Encoding ascii
}
