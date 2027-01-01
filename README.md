# ci-workflows

<p align="center">
  <img src="assets\ci-cd-automation-workflow.png" alt="ci/cd workflows github actions logo" width="180">
</p>

<p align="center">
  <strong>Less YAML. More building.⚡</strong>
</p>

A growing collection of reusable GitHub Actions workflows and composite actions for CI/CD automation.

**[🌐 Website](https://ruchirchawdhry.github.io/ci-workflows/) · [📚 Documentation](https://ruchirchawdhry.github.io/ci-workflows/docs/)**

I built this repository to keep my projects consistent without maintaining the same pipelines everywhere. It's designed to be lightweight, modular, and easy for anyone to reuse.

Python workflows intentionally use **uv** throughout. This is an opinionated toolkit, not a package-manager abstraction.

## What's inside?

- **Reusable workflows:** Complete CI/CD jobs that can be called directly from other repositories.
- **Composite actions:** Smaller building blocks you can combine into your own workflows.
- **Standalone templates:** Ready-to-adapt workflows for projects that need more control.

## What does it cover?

| Area | Tools & capabilities |
|---|---|
| Copier | [Template rendering and validation](docs/copier-ci.md), Python CLI, FastAPI, WinUI and Chromium |
| Python | [uv monorepo CI](docs/python-cli.md), Ruff, pytest, wheel builds, compatibility checks, [pytest matrices and reporter evidence](docs/python-reporter-ci.md) |
| JavaScript / TypeScript | [Node.js CI](docs/node-ci.md), Electron, Svelte, npm/pnpm/Yarn, builds |
| Chromium releases | [Validated GitHub releases](docs/chromium-release.md), Copier archives, extension ZIPs and performance reports |
| C# / .NET | [Build, VSTest, NuGet packages and release candidates](docs/csharp-ci.md) |
| PowerShell | PSScriptAnalyzer, Pester, syntax validation |
| CI infrastructure | [Selective CI, Node setup, caching, evidence, yq and release publishing](docs/central-ci-foundation.md) |
| Go Task | [Pinned Task setup](actions/setup-task/README.md), Ubuntu and Windows runners |
| GUI capture | [Foreground Windows screenshots](actions/capture-screenshot/README.md) with ScreenOx (.NET 10) |
| Packaging | Scoop, build artifacts, GitHub Releases |
| Security | Actionlint, Zizmor, Semgrep; [repository ruleset provisioning](docs/repo-ruleset.md) |
| Dependency maintenance | [Central Dependabot profiles, synchronization and guarded auto-merge](docs/dependabot.md) |
| Automation | Testing, linting, publishing, release pipelines |
| Documentation | [GitHub Wiki publishing](docs/wiki-publish.md), [portfolio sitemap](docs/sitemap-index.md), [RSS feeds](docs/rss.md), [Pinterest RSS](docs/pinterest-rss.md) |
| Websites | [Astro GitHub Pages](docs/pages-astro.md), [PowerShell module documentation](docs/powershell-module-pages.md), protected deployment |

## Composite actions

| Action | Description | Docs |
|---|---|---|
| [seo-audit](actions/seo-audit/action.yml) | Audit published sites for SEO, crawlability and AI discovery | [Guide](docs/seo-audit.md) |
| [pinterest-feed](actions/pinterest-feed/action.yml) | Generate branded portrait cards and validated RSS 2.0 feeds for Pinterest auto-publishing | [Guide](docs/pinterest-rss.md) |
| [screenshots](actions/screenshots/action.yml) | Install ScreenOx, run screenshot scenarios, upload PNG evidence and open optional screenshot-only PR | [README](actions/screenshots/README.md) |
| [capture-screenshot](actions/capture-screenshot/action.yml) | Capture foreground windows, accessibility trees, controls and menus via ScreenOx (WinApp only for optional UIA interactions) | [README](actions/capture-screenshot/README.md) |
| [checkout](actions/checkout/action.yml) | Checkout with `persist-credentials: false` by default; single SHA pin | — |
| [csharp-ci](actions/csharp-ci/action.yml) | Install pinned .NET SDK, build, run VSTest, and pack NuGet packages | — |
| [detect-changes](actions/detect-changes/action.yml) | Filter changed paths for selective CI using dorny/paths-filter | — |
| [homebrew-formula](actions/homebrew-formula/action.yml) | Generate exact-checksum Homebrew formulas from tested macOS archives | — |
| [homebrew-test](actions/homebrew-test/action.yml) | Validate brew install and CLI from an isolated local tap | — |
| [package-promotion](actions/package-promotion/action.yml) | Resolve public GitHub releases and produce Scoop/Homebrew package updates | — |
| [powershell-checks](actions/powershell-checks/action.yml) | PSScriptAnalyzer, Pester, and syntax validation for PowerShell | — |
| [powershell-module-build](actions/powershell-module-build/action.yml) | Stage, ZIP, and verify PowerShell module imports and exports | — |
| [publish-release](actions/publish-release/action.yml) | Verify release assets and create GitHub Releases with checksums | — |
| [python-checks](actions/python-checks/action.yml) | Opinionated uv-only Python lint, format, test, and CLI smoke checks | — |
| [scoop-manifest](actions/scoop-manifest/action.yml) | Generate portable Scoop manifests from tested Windows executables | — |
| [scoop-test](actions/scoop-test/action.yml) | Install and exercise Scoop apps from a temporary local HTTP source | — |
| [setup-node](actions/setup-node/action.yml) | Set up Node with lockfile-selected package manager and caching | — |
| [setup-task](actions/setup-task/action.yml) | Install pinned Go Task binary on Linux or Windows | [README](actions/setup-task/README.md) |
| [setup-uv](actions/setup-uv/action.yml) | Install latest uv with pinned Python 3.14.7 and consistent caching | — |
| [setup-yq](actions/setup-yq/action.yml) | Install exact yq binary with SHA-256 verification | — |
| [test-python-cli](actions/test-python-cli/action.yml) | Install a built wheel into a clean uv environment and test the CLI | — |
| [upload-evidence](actions/upload-evidence/action.yml) | Upload build artifacts with consistent retention and provenance | — |

## Getting started

Choose what fits your project:

- **Use a reusable workflow** when you want an entire CI job handled for you.
- **Use a composite action** when you only need a particular step.
- **Copy a standalone template** when you want full control over the workflow.

Workflows and actions will be documented with usage examples as they're added.

## Philosophy

Keep it simple. Test what matters. Reuse what works.

The goal isn't to build the most complicated CI/CD system. It's to make reliable automation easier to maintain, one project at a time.

Contributions and suggestions are welcome!
