# Reusable Python reporter CI

All four workflows run on ubuntu-slim. Consumer repositories own their triggers, paths, dependency declarations and benchmark scripts. Pin each call to a reviewed ci-workflows commit.

- python-pytest.yml: Optional matrix-json for a JSON list of Python/pytest-major pairs; when empty, runs once using python-version and pytest-major. uv sync selects the test extra and pytest-N dependency group. Set use-pytest-group: false when the project declares its pytest constraint directly, and optionally set pytest-spec to a PEP 440 range. Verify the actual versions before testing. Optional CLI, reporter smoke and overhead commands run in the same synced environment. Overhead summary and artifacts use central evidence upload.
- python-ruff-autofix.yml: Ruff autoformat and fixes on push or branch dispatch only; regular non-force pushes and branch-head checks. Unsafe fixes default off. Configure workflow filename lists and changed path prefixes for redispatch after bot commits. Pull requests run read-only shared python-checks. The caller must grant contents: write and actions: write to the reusable job; the individual read-only job does not use them.
- python-reporter-baseline.yml: pass reporters-json (array of identifiers). Consumer runner accepts --reporter, writes benchmarks/results/<reporter>/ and summary.json. Uses isolated uv projects as implemented by the consumer script; preserves artifacts even on errors.
- python-terminal-gallery.yml: same reporter matrix plus success/failure color runs, Linux Xvfb/xterm capture and consumer gallery assembly. Publish defaults false; when true only the default-branch push/dispatch can write screenshots/baseline. Grant contents: write to the caller job when enabling publication.

Example compatibility call:

```yaml
jobs:
  tests:
    uses: RuchirChawdhry/ci-workflows/.github/workflows/python-pytest.yml@main
    with:
      matrix-json: '[{"python":"3.10","pytest":"8"},{"python":"3.13","pytest":"8"},{"python":"3.13","pytest":"9"}]'
      cli-command: pytest-context
      smoke-command: python benchmarks/run.py --reporter pytest-context --current-env
      overhead-command: python benchmarks/overhead.py --tests 100 --repeats 5
```

The optional commands are trusted caller-defined shell commands, not user or PR title input. No release publication is implied. Artifact retention follows upload-evidence defaults (14 days). Existing Python CLI and compatibility explorer workflows remain unchanged.
