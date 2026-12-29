$ErrorActionPreference = 'Stop'
$version = '0.5.0'
$tools = Join-Path $env:RUNNER_TEMP "central-screenox-$version"
# Keep the pinned tool outside the checkout and ignore caller NuGet/global.json files.
Push-Location $env:RUNNER_TEMP
try {
    if (!((& dotnet --list-sdks) -match '^10\.')) { throw 'ScreenOx requires the preinstalled .NET 10 SDK' }
    if (!((& dotnet --list-runtimes) -match '^Microsoft\.WindowsDesktop\.App 10\.')) {
        throw 'ScreenOx requires the preinstalled .NET 10 Windows Desktop Runtime'
    }
    if (!(Test-Path -LiteralPath (Join-Path $tools 'screenox.exe') -PathType Leaf)) {
        $config = Join-Path $env:RUNNER_TEMP "central-screenox-nuget-$version.config"
        '<configuration><packageSources><clear/><add key="nuget.org" value="https://api.nuget.org/v3/index.json"/></packageSources></configuration>' |
            Set-Content -LiteralPath $config -Encoding utf8
        & dotnet tool install ScreenOx --version $version --tool-path $tools --configfile $config
        if ($LASTEXITCODE -ne 0) { throw "ScreenOx $version installation failed" }
    }
    & (Join-Path $tools 'screenox.exe') --help | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'ScreenOx cannot run on this runner' }
    $tools >> $env:GITHUB_PATH
} finally { Pop-Location }
