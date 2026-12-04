# Set up Go Task

Installs an exact version of the [official Task CLI](https://taskfile.dev/) in the current job, without installing Go or requiring administrator privileges.

```yaml
- name: Set up Go Task
  uses: RuchirChawdhry/ci-workflows/actions/setup-task@main
  with:
    version: '3.42.1'
    cache: 'true'
- run: task --version
```

Pin the action to a reviewed commit SHA for reproducible CI.

## Supported runners

The smoke matrix is limited to `ubuntu-latest`, `ubuntu-slim`, `windows-2022`, `windows-2025` and `windows-latest`. Linux uses Bash, curl, tar and coreutils; Windows uses Git Bash for common validation and PowerShell 7 for installation. The asset mapping handles x64 and ARM64, but the listed standard hosted runners exercise x64. macOS is unsupported.

## Inputs and outputs

| Input | Default | Description |
| --- | --- | --- |
| version | 3.42.1 | Exact stable version, optionally prefixed with v. Ranges and latest are refused. |
| cache | true | Enable archive caching by OS/architecture/version. |

Output: `version` is the normalized verified version.

The action fetches the upstream SHA-256 manifest on every invocation, verifies the cached or downloaded archive before extraction, replaces an invalid cached archive with a verified download, and installs into the job's runner temporary directory. It verifies the version before and after adding the directory to PATH. No third-party Task setup wrapper or global package manager is required. The upstream manifest is retrieved over HTTPS; this is checksum verification, not independent signature verification. Network access to GitHub Releases is needed even on cache hits.

The smoke workflow executes a real Taskfile on all five runner labels. ARM64 is mapped but not independently exercised by this matrix.
