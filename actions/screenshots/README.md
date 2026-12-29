# Windows screenshots composite

Install the pinned ScreenOx .NET tool from NuGet using the preinstalled .NET 10 SDK and Desktop Runtime. Run your application's existing screenshot scenarios, validate every new PNG, upload all evidence, copy only PNGs into the repository's screenshot directory, and optionally open a screenshot-only PR.

```yaml
permissions:
  contents: write
  pull-requests: write
jobs:
  capture:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      # Build the application and install its own dependencies first.
      - uses: RuchirChawdhry/ci-workflows/actions/screenshots@main
        with:
          capture-command: npm run test:visual:windows
          pull-request: 'true'
          dir-name: screenshots/
          dir-location: ./
```

Pin to a tested central commit. The scenario receives the absolute, fresh temporary `SCREENSHOT_DIR` path. Write uniquely named PNGs there; additional logs and JSON are uploaded to Actions but never committed. Use ScreenOx for native Windows capture, not WinApp or desktop pixels masquerading as a window. The action intentionally leaves application-specific setup and UI navigation to the caller. The lower-level `capture-screenshot` action remains available for individual HWND captures.

| Input | Default | Meaning |
| --- | --- | --- |
| capture-command | required | Trusted PowerShell scenario command |
| pull-request | true | Open a screenshot-only PR on successful changed capture of the default-branch tip |
| dir-name | screenshots/ | One folder name; trailing slash optional |
| dir-location | ./ | Parent path relative to repository root (e.g. docs/gallery/) |
| pr-token | github.token | Optional scoped token with Contents and Pull requests write |
| artifact-name | screenshots | Unique evidence artifact name |

Outputs: `path` (absolute final directory), `artifact-id`, `pr-url` (empty if disabled, unchanged, or source commit differs from the default-branch tip).

For artifact-only runs use `pull-request: 'false'` with contents read. For PR publishing use trusted manual or push runs with the permissions above, never untrusted pull-request code. Enable **Allow GitHub Actions to create and approve pull requests** in the caller repository's Actions settings, or supply an explicitly scoped token through `pr-token`. If the token cannot create PRs, the action fails after pushing the screenshot-only branch and provides a compare link. It never pushes to main or approves/merges the PR.

A visual-review tag or branch pointing at the current default-branch commit is also eligible. If its commit differs, artifacts are still produced, but no PR is opened against unrelated source. Existing screenshots are not deleted. Only freshly validated PNGs are staged; stale or failed capture output is not published.
