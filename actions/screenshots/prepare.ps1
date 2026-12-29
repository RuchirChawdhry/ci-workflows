$ErrorActionPreference = 'Stop'
if ($env:RUNNER_OS -ne 'Windows') { throw 'Screenshots require a Windows runner' }
if ($env:CREATE_PR -cnotin @('true', 'false')) { throw 'pull-request must be true or false' }
if ($env:CREATE_PR -ceq 'true' -and $env:GITHUB_EVENT_NAME -notin @('workflow_dispatch', 'push')) {
    throw 'PR publishing is allowed only from trusted push or manual runs; use pull-request: false elsewhere'
}
$root = [IO.Path]::GetFullPath($env:GITHUB_WORKSPACE)
$name = $env:DIR_NAME.TrimEnd('/', '\')
$location = $env:DIR_LOCATION
if ($name -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._ -]*$' -or $name.EndsWith('.') -or $name.EndsWith(' ')) {
    throw 'dir-name must be one valid folder name'
}
if ([string]::IsNullOrWhiteSpace($location) -or [IO.Path]::IsPathRooted($location) -or
    $location -match '[:\r\n]' -or @($location -split '[/\\]' | Where-Object { $_ -in @('..', '.git') }).Count) {
    throw 'dir-location must be a repository-relative directory without parent traversal or .git'
}
$destination = [IO.Path]::GetFullPath((Join-Path $location $name), $root)
$prefix = $root.TrimEnd('/', '\') + [IO.Path]::DirectorySeparatorChar
if (!$destination.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Screenshot directory must be inside the repository'
}
# Refuse link/reparse-point ancestors to prevent writing outside the checkout.
$current = $root
foreach ($part in ([IO.Path]::GetRelativePath($root, $destination) -split '[/\\]')) {
    $current = Join-Path $current $part
    if (Test-Path -LiteralPath $current) {
        $item = Get-Item -LiteralPath $current -Force
        if (!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Unsafe screenshot destination: $current"
        }
    }
}
$staging = Join-Path $env:RUNNER_TEMP ('central-screenshots-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $staging -Force | Out-Null
"staging=$staging" >> $env:GITHUB_OUTPUT
"destination=$destination" >> $env:GITHUB_OUTPUT
