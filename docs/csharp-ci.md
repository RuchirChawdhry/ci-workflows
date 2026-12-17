# C# CI

Use `.github/workflows/csharp-ci.yml` for checkout, .NET SDK setup from `global.json`, a Release build, VSTest and optional NuGet packing. It uploads TRX reports and, on successful packaging, the packages and SHA-256 checksums. It never publishes or creates tags. Use Windows for WPF and WinUI.

```yaml
jobs:
  verify:
    uses: RuchirChawdhry/ci-workflows/.github/workflows/csharp-ci.yml@REVIEWED_COMMIT_SHA
    with:
      build-target: MyProject.slnx
      test-projects: |
        tests/MyProject.Tests/MyProject.Tests.csproj
      pack-projects: |
        src/MyProject/MyProject.csproj
```

List projects relative to the checkout root and include them in the build target. Test projects must use VSTest with TRX output; a Microsoft.Testing.Platform-only test runner is not supported by this action. Omit `pack-projects` for build-and-test only. The default preview package version is `0.0.0-ci`. Set `allow-empty-tests: true` temporarily for test scaffolds, not to suppress failed tests. For signed-off release candidates, set `stable-tag-release: true` and run on an existing stable tag, e.g. `v1.0.0`; every suite must have passing tests, regardless of the empty-test option.

Use the `actions/csharp-ci` composite directly if the caller needs more steps in the same job. Check out the project first. It returns directories as `test-results` and `packages`; the wrapper handles uploads.
