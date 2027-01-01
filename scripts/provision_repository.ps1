#Requires -Version 7.0
<#
.SYNOPSIS
Create a GitHub repository from an explicitly approved local project, wait for
its bootstrap CI, then reconcile the standard default-branch ruleset.
.DESCRIPTION
Requires a committed project with an always-run required-ci workflow, Git, gh,
and Python. Does not publish packages or modify existing repository visibility.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+$')]
    [string] $Repository,
    [Parameter(Mandatory)][ValidateSet('Public','Private')][string] $Visibility,
    [string] $Path = '.',
    [string[]] $Check = @('required-ci'),
    [ValidateRange(1,1800)][int] $WaitSeconds = 600
)
$ErrorActionPreference = 'Stop'
$repoPath = (Resolve-Path -LiteralPath $Path).Path
Push-Location -LiteralPath $repoPath
try {
    $root = git rev-parse --show-toplevel
    if ($LASTEXITCODE -or ([IO.Path]::GetFullPath($root) -ne [IO.Path]::GetFullPath($repoPath))) {
        throw 'Path must be the root of the intended Git checkout.'
    }
    $head = git rev-parse HEAD
    if ($LASTEXITCODE) { throw 'Project must have an initial committed Git checkout.' }
    if (git status --porcelain) { throw 'Commit or reconcile local changes before provisioning.' }
    $branch = git branch --show-current
    if ($LASTEXITCODE -or $branch -ne 'main') { throw 'Bootstrap from committed main.' }
    # Query via gh API and distinguish actual not-found from authentication or transport errors.
    $meta = gh api "repos/$Repository" 2>&1
    $code = $LASTEXITCODE
    if ($code -eq 0) {
        $existing = $meta | Out-String | ConvertFrom-Json
        if ($existing.visibility -ine $Visibility) { throw 'Refusing to change existing visibility.' }
        if ($existing.default_branch -ne $branch) { throw 'Remote default branch differs.' }
        $remoteHead = gh api "repos/$Repository/branches/$branch" --jq .commit.sha
        if ($LASTEXITCODE -or $remoteHead -ne $head) {
            throw 'Remote default-branch HEAD differs from local HEAD; reconcile first. No push attempted.'
        }
    } else {
        if (($meta | Out-String) -notmatch 'HTTP 404') { throw "Repository lookup failed: $meta" }
        if (git remote) { throw 'Local project already has a remote; refusing to create a repository.' }
        $visibilitySwitch = '--' + $Visibility.ToLowerInvariant()
        if (-not $PSCmdlet.ShouldProcess($Repository, "Create $Visibility GitHub repository and push committed project")) { return }
        gh repo create $Repository $visibilitySwitch --source . --remote origin --push
        if ($LASTEXITCODE) { throw 'Repository creation/push failed. Inspect GitHub before retrying.' }
    }
    if ($PSCmdlet.ShouldProcess($Repository, 'Wait for successful CI and apply standard branch ruleset')) {
        $argsList = @((Join-Path $PSScriptRoot 'repo_ruleset.py'), $Repository, '--apply', '--wait-seconds', $WaitSeconds)
        foreach ($name in $Check) { $argsList += @('--check', $name) }
        python @argsList
        if ($LASTEXITCODE) { throw 'Remote repository exists, but the CI/ruleset gate did not verify. Retry after fixing CI.' }
    }
} finally { Pop-Location }
