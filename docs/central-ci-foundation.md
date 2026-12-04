# Central CI foundation

All actions are SHA-pinned internally. Pin consumers to a reviewed commit. Examples use main for readability.

- **detect-changes**: accepts a paths-filter mapping or file; outputs the JSON component array. Use contents: read and pull-requests: read for PRs, and a full-history checkout plus explicit base/head for pushes. Keep an always-running required check and run all selected suites if detection fails.
- **setup-node**: Node 24 default, optional version file, npm/pnpm/Yarn lockfile detection, pinned Corepack fallback, optional package-store caching keyed by runner OS, architecture, exact Node and manager versions and dependency digest. It does not install dependencies; callers retain frozen installs. Cache downloads only, never node_modules.
- **upload-evidence**: accepts artifact name/path, missing-file policy, retention (14 days default), compression (6 default), and exposes artifact ID, URL, digest. The step summary associates artifact with run and commit. Use compression 0 for already compressed PNG/ZIP, and always() for optional diagnostics. Hidden files excluded; explicitly select non-sensitive evidence.
- **setup-yq**: portable native Linux/Windows binary, default v4.54.3 pinned per architecture to release asset SHA-256. Alternate exact versions need their binary digest. No Docker, admin privileges or package manager.
- **publish-release**: create-only GitHub CLI publication; existing tag must resolve to target, new tag must not already exist, selected assets must exist, exact SHA256SUMS.txt verified or generated. Supports title, notes, draft, prerelease, latest and dry-run. Caller supplies contents: write only to trusted publish job. Dry run uses no release API. Never publishes during PR/merge-group events. Release publication is not atomic across remote asset uploads; failed releases require manual inspection. Serialize publishers at workflow level.

```yaml
- uses: RuchirChawdhry/ci-workflows/actions/setup-node@main
  with:
    project-path: app
- run: npm ci
  working-directory: app
- uses: RuchirChawdhry/ci-workflows/actions/setup-yq@main
- run: yq '.tasks | keys' Taskfile.yml
- uses: RuchirChawdhry/ci-workflows/actions/upload-evidence@main
  if: always()
  with:
    name: evidence
    path: |
      reports/
      screenshots/
    if-no-files-found: warn
    compression-level: '0'
- uses: RuchirChawdhry/ci-workflows/actions/publish-release@main
  with:
    tag: v1.0.0
    asset-directory: dist
    files: '*.zip'
    checksum: generate
    dry-run: 'true'
```

Measured cache-hit rates and elapsed time are not yet established. Treat cache stores as disposable; lockfiles and frozen installs remain authoritative. Do not cache credentials, installed environments, or release outputs.

## Selective routing in this repository

The always-running Selective CI workflow reads .github/ci-paths.yml and calls Node, Go Task, weekly release and foundation smoke workflows only when relevant. Manual dispatch runs every suite; failed or unavailable change detection, initial pushes, large PRs and shared routing changes select all four groups. The Selective CI gate checks every selected suite; the original Workflow contract tests still run unconditionally. Existing PowerShell, Python compatibility/monorepo, Astro, RSS and other specialized smoke workflows retain their independent triggers. The open Windows screenshot PR is not modified by this change.

Integrated consumers: node-ci, chromium-release and the Chromium branch of copier-ci use shared Node setup; node-ci, python-build, chromium-release, copier-ci and vscode-extension-ci use evidence upload. Weekly and Chromium publication delegate to the create-only publisher. Python build, compatibility, quality checks and contract tests enable uv caching. Specialized VS Code, Astro and Gradle setup/cache paths are preserved. The five-runner foundation matrix exercises yq and artifact outputs; publication dry runs verify checksums and rejection of tampering without write permissions.
