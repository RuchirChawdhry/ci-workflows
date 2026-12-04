# Capture foreground screenshot (Windows)

Capture the already-active window or its application in the current interactive Windows desktop using Microsoft WinApp CLI. Optionally export one consolidated accessibility JSON, capture individual controls and explore menus. The action does not launch applications or capture the entire desktop. It can target an explicit HWND or PID when foreground discovery is unavailable (for example, in hosted CI).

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
| window-hwnd | empty | Explicit decimal HWND to capture without requiring foreground access in the calling runner step. |
| app-pid | empty | Explicit process ID (used for process-wide capture or to verify a window's owner). |
| capture-mode | foreground | foreground: one window's visible screen region; application: WinApp composite of windows associated with the foreground process. |
| capture-tree | false | Export the application UIA tree as one JSON file. Automatically enabled for control or menu capture. |
| tree-depth | 25 | Inspection depth (1–100); WinApp may impose additional limits. |
| capture-menus | false | Explore visible enabled UIA MenuItems that expose a collapsed ExpandCollapse state; never click/invoke leaves. |
| menu-depth | 5 | Maximum nested menu depth (1–10). |
| menu-limit | 30 | Maximum menu expansion attempts (1–100). |
| capture-controls | false | Capture individual visible UIA elements, including disabled controls and newly exposed menu controls. |
| control-selectors | empty | Optional newline-separated exact WinApp selectors or AutomationIds; otherwise capture all visible addressable controls. |
| control-limit | 0 | Maximum control image attempts across all states; 0 means unlimited, otherwise 1–5000. |
| setup-winapp | true | Install WinApp CLI v0.8.0 using Microsoft's pinned setup action; false reuses a compatible CLI on PATH. |

Outputs: `path` (absolute PNG path), `hwnd` (decimal foreground window handle), `tree-path` (single consolidated JSON), `menus-path`, `controls-path` (optional absolute paths).

## Capture application evidence

```yaml
- name: Capture application and menus
  id: screenshot
  uses: RuchirChawdhry/ci-workflows/actions/capture-screenshot@main
  with:
    output: screenshots/application.png
    capture-mode: application
    capture-tree: 'true'
    capture-menus: 'true'
    capture-controls: 'true'
    tree-depth: '25'
    menu-depth: '5'
    menu-limit: '30'
```

Produces application.png, one application.tree.json, application.controls/ containing individual PNGs and application.menus/ containing sequential open-menu application PNGs and optional popup crops. No text export, separate manifest or per-menu JSON files. The single JSON contains the initial accessibility tree and menu-state snapshots in snapshots, with menus and controls arrays linking each image to its window, selector, state and relative path. Upload screenshots/ to retain all evidence. Choose a fresh output stem; existing control/menu evidence directories are refused. The main screenshot and consolidated JSON may remain if a later optional step fails.

Application mode targets the supplied app-pid or the PID owning the targeted HWND/foreground window, not every process in an application suite. WinApp may compose multiple windows, and can omit unowned popups or inaccessible windows. Tree snapshots include disabled and offscreen elements that UIA exposes, but not undisclosed or virtualized controls, and can be depth-limited. Inspect hasMoreChildren and coverage.TruncatedTree before treating an export as complete. Individual controls are captured using `winapp ui screenshot <selector> -w <hwnd> --output <png>`. No type allowlist is used; top-level window roots already have application evidence. Controls with no unique selector, offscreen or zero-sized bounds are recorded as skipped; failures and limit exhaustion are reported in controlCoverage. No automatic scrolling, tab switching, or arbitrary control activation is performed. When menu capture is enabled, newly visible controls are also captured. Control PNGs are crops of current UI pixels, not independent re-renderings. The JSON preserves raw WinApp tree snapshots without depth-limited reserialization.

Menu exploration is opt-in because expanding menus changes UI state. It only uses explicit ExpandCollapse actions on visible enabled MenuItems, waits for expanded state and newly visible items, captures evidence, recursively explores newly visible expandable submenus, then collapses each branch. It never clicks leaf commands, guesses context-menu targets, opens arbitrary buttons or claims coverage of custom menus that do not expose UIA patterns. It may leave menus changed if the provider fails to collapse; an error stops exploration when collapse cannot be verified. The consolidated JSON records bounds, initial visible items, per-branch status and errors. The menu PNG is an application composite; a separate popup crop is saved when WinApp exposes a new Menu container. Unsupported menus and unowned overlays may not appear in the PNG; inspect the artifacts. No menu discovery is not proof that the application has no menus. Depth/attempt bounds are reported, not silently treated as exhaustive. The UIA JSON can include sensitive control names and values; publish only from trusted test applications.

For workflows where installing tooling might disturb focus, install WinApp first, launch the app, and call this action with `setup-winapp: 'false'`.

**Hosted runner note:** The synthetic WinForms fixture initially failed on all three hosted Windows labels because `GetForegroundWindow` returned no usable window in the action step, even though the separate GUI fixture published its own foreground HWND. The synthetic fixture was launched through a hidden PowerShell process, so this does not establish a general limitation for Notepad or other real apps. Prefer passing `window-hwnd` (and optionally `app-pid`) from your app launcher. The explicit HWND path uses WinApp's default capture (WGC/PrintWindow), not `--capture-screen`, so it avoids forcing the calling step to own the foreground. Passing only `app-pid` requires `capture-mode: application`. An accessible graphical desktop may still be required by WinApp; CI acceptance must prove that capture works, otherwise use an interactive self-hosted runner.

Without an explicit target, in foreground mode the action queries GetForegroundWindow immediately before capture and passes that handle to `winapp ui screenshot -w <hwnd> --capture-screen`. WinApp checks foreground ownership before reading the window's on-screen region, including visible overlays. A race can still occur between the action's observation and WinApp's foreground verification; WinApp can reactivate the selected window. Use the title guard where capturing the wrong window is unacceptable. No full-desktop fallback is attempted. ImageMagick verifies PNG format, dimensions and average alpha before publication. The smoke test uses ImageMagick's unique-color count on real Notepad screenshots, rather than hand-written pixel sampling.

Supported runner labels: windows-2022, windows-2025, windows-latest. An unlocked interactive desktop in the same session as the application is required; service/session-zero, locked desktops and protected content are not supported. Windows Server 2022 compatibility and hosted desktop availability must be established by the smoke matrix; no interactive session provisioning is attempted. The caller controls launch, readiness, cleanup and artifact upload. Do not capture sensitive desktop content; uploaded screenshots follow the caller's artifact access policy.

## Notepad acceptance test

The smoke matrix now launches the actual Windows Notepad with a unique document (without a hidden PowerShell parent). First it tests direct WinApp inspect and screenshot; then the composite; then the consolidated accessibility JSON, individual control images and menu capture. The previous synthetic WinForms test was removed. The real Notepad test also caught a stale helper name in popup capture, which has now been corrected. These separate checks distinguish failures in the native launch, direct WinApp capture, wrapper and optional accessibility features.

## Image verification

ImageMagick's `magick` executable must be on PATH. ImageMagick is included in the Windows 2022 and Windows 2025 GitHub-hosted images. The composite calls `verify-image.ps1` for every image, using native ImageMagick metadata and statistics to verify PNG format, positive dimensions and nonzero mean alpha. It does not enforce non-uniformity on individual controls: a valid control can be one solid color.

The Notepad smoke matrix additionally runs `verify-image.ps1 -RequireNonUniform` on both direct WinApp and composite screenshots. ImageMagick composites transparency against black and reports its built-in unique-color count (`%k`). No hardcoded coordinates, color thresholds or custom pixel-scanning loops.
