# Capture foreground screenshot (Windows)

Capture the already-active window in the current interactive Windows desktop using Microsoft WinApp CLI. The action does not launch applications, select a background application, or capture the entire desktop.

```yaml
- name: Capture foreground application
  id: screenshot
  uses: RuchirChawdhry/ci-workflows/actions/capture-screenshot@main
  with:
    output: screenshots/main.png
    expected-title: My Application
- name: Upload screenshot
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
  with:
    name: application-screenshot
    path: ${{ steps.screenshot.outputs.path }}
```

Pin the action to a reviewed commit for reproducibility.

| Input | Default | Meaning |
| --- | --- | --- |
| output | screenshots/foreground.png | Workspace-relative or absolute PNG path. Replaces existing file only on successful capture. |
| expected-title | empty | Optional exact, case-sensitive window title guard. |
| setup-winapp | true | Install WinApp CLI v0.8.0 using Microsoft's pinned setup action; false reuses a compatible CLI on PATH. |

Outputs: `path` (absolute PNG path), `hwnd` (decimal window handle).

For workflows where installing tooling might disturb focus, install WinApp first, launch the app, ensure it is foregrounded, then call this action with `setup-winapp: 'false'`.

The action queries GetForegroundWindow immediately before capture and passes that handle to `winapp ui screenshot -w <hwnd> --capture-screen`. WinApp checks foreground ownership before reading the window's on-screen region, including visible overlays. A race can still occur between the action's observation and WinApp's foreground verification; WinApp can reactivate the selected window. Use the title guard where capturing the wrong window is unacceptable. No full-desktop fallback is attempted. The screenshot is decoded as PNG before publication. A valid PNG is not proof of nonblank content; the smoke test independently checks known fixture pixels.

Supported runner labels: windows-2022, windows-2025, windows-latest. An unlocked interactive desktop in the same session as the application is required; service/session-zero, locked desktops and protected content are not supported. Windows Server 2022 compatibility and hosted desktop availability must be established by the smoke matrix; no interactive session provisioning is attempted. The caller controls launch, readiness, cleanup and artifact upload. Do not capture sensitive desktop content; uploaded screenshots follow the caller's artifact access policy.
