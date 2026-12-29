$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $env:GITHUB_WORKSPACE
$base = $env:DEFAULT_BRANCH
if ([string]::IsNullOrWhiteSpace($base)) { throw 'Default branch is unavailable' }
$encoded = [Uri]::EscapeDataString($base)
$baseSha = (& gh api "repos/$env:GITHUB_REPOSITORY/git/ref/heads/$encoded" --jq '.object.sha' | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $baseSha -notmatch '^[a-f0-9]{40}$') { throw 'Could not resolve default-branch tip' }
$head = (& git rev-parse HEAD | Out-String).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not resolve checkout commit' }
if ($baseSha -ne $head) {
    'Capture revision is not the current default-branch tip. Artifact retained; no screenshot PR opened.' >> $env:GITHUB_STEP_SUMMARY
    return
}
& git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { throw 'Refusing to publish with pre-existing staged changes' }
# Stage exactly the PNGs from this successful run, never report.txt or other build output.
foreach ($file in @(Get-ChildItem -LiteralPath $env:STAGING -Recurse -File -Filter '*.png')) {
    $relative = [IO.Path]::GetRelativePath($env:STAGING, $file.FullName)
    $target = [IO.Path]::GetRelativePath($env:GITHUB_WORKSPACE, (Join-Path $env:DESTINATION $relative))
    & git --literal-pathspecs add -f -- $target
    if ($LASTEXITCODE -ne 0) { throw "Could not stage screenshot $target" }
}
& git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    'Screenshots unchanged; no PR needed.' >> $env:GITHUB_STEP_SUMMARY
    return
}
if ($LASTEXITCODE -ne 1) { throw 'Could not compare staged screenshots' }
$branch = "automation/screenshots-$env:GITHUB_RUN_ID-$env:GITHUB_RUN_ATTEMPT"
& git switch -c $branch
if ($LASTEXITCODE -ne 0) { throw 'Could not create screenshot branch' }
& git -c user.name='github-actions[bot]' -c user.email='41898282+github-actions[bot]@users.noreply.github.com' commit -m 'docs: refresh screenshots'
if ($LASTEXITCODE -ne 0) { throw 'Could not commit screenshots' }
# The caller should use checkout with persist-credentials: false. Use the same
# token for pushing and creating the PR, without putting it into a remote URL.
& gh auth setup-git --hostname github.com
if ($LASTEXITCODE -ne 0) { throw 'Could not configure GitHub CLI credential helper' }
& git -c 'http.https://github.com/.extraheader=' push origin "HEAD:refs/heads/$branch"
if ($LASTEXITCODE -ne 0) { throw 'Could not push screenshot branch; check Contents write permission' }
$runUrl = "$env:GITHUB_SERVER_URL/$env:GITHUB_REPOSITORY/actions/runs/$env:GITHUB_RUN_ID"
$pr = (& gh pr create --repo $env:GITHUB_REPOSITORY --base $base --head $branch --title 'Refresh screenshots' --body "Automated screenshot refresh using ScreenOx. Source: $head. Run: $runUrl" | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $pr -notmatch '^https://') {
    $compare = "$env:GITHUB_SERVER_URL/$env:GITHUB_REPOSITORY/compare/$base...${branch}?expand=1"
    "Screenshot branch pushed. [Open PR]($compare). Enable Actions PR creation or pass pr-token." >> $env:GITHUB_STEP_SUMMARY
    throw 'Screenshot PR creation failed; check Pull requests write permission and repository Actions settings'
}
"pr-url=$pr" >> $env:GITHUB_OUTPUT
"[Screenshot update PR]($pr)" >> $env:GITHUB_STEP_SUMMARY
