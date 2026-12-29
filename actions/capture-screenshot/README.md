# Capture Windows screenshots with ScreenOx

Capture an already-running window with [ScreenOx](https://github.com/RuchirChawdhry/ScreenOx) 0.5.0 from NuGet. No .NET installation step: the Windows 2025 and Windows latest hosted runners already include the required .NET 10 SDK and Windows Desktop Runtime.

```yaml
- name: Capture application
  id: screenshot
  uses: RuchirChawdhry/ci-workflows/actions/capture-screenshot@main
  with:
    window-hwnd: ${{ steps.launch.outputs.hwnd }}
    output: screenshots/main.png
- name: Upload screenshot
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
  with:
    name: application-screenshot
    path: ${{ steps.screenshot.outputs.path }}
```

Pin the action to a reviewed commit for reproducibility. The default path uses ScreenOx's passive WGC window capture, including when the window is occluded. No WinApp install is needed for a single window. Explicit HWND is recommended; the default uses the current foreground HWND. The action never launches an app and does not silently fall back to desktop pixels.

| Input | Default | Meaning |
| --- | --- | --- |
| output | screenshots/foreground.png | Workspace-relative or absolute PNG path. Replaced only on successful capture. |
| expected-title | empty | Exact, case-sensitive window title guard. |
| window-hwnd | empty | Explicit decimal HWND. |
| app-pid | empty | Process ID for application capture or HWND owner validation. |
| capture-mode | foreground | One passive window or composite of discovered process windows. |
| capture-tree | false | Export one consolidated UIA JSON file. Automatically enabled for control/menu capture. |
| tree-depth | 25 | Inspection depth (1–100). |
| capture-menus | false | Opt-in exploration of visible enabled expandable UIA menus. |
| menu-depth | 5 | Maximum menu nesting depth (1–10). |
| menu-limit | 30 | Maximum expansion attempts (1–100). |
| capture-controls | false | Individual visible UIA control images. |
| control-selectors | empty | Newline-separated exact WinApp selectors or AutomationIds. |
| control-limit | 0 | Maximum control attempts (0 unlimited; otherwise 1–5000). |
| setup-screenox | true | Install pinned ScreenOx via the runner's existing .NET 10; false reuses screenox on PATH. |
| setup-winapp | true | Install WinApp v0.8.0 only when application discovery, a UIA tree, controls or menu interaction is requested; false reuses existing winapp. |

Outputs: `path`, `hwnd`, `tree-path`, `menus-path`, `controls-path` (absolute paths except decimal HWND).

## Application and control evidence

```yaml
- uses: RuchirChawdhry/ci-workflows/actions/capture-screenshot@main
  with:
    output: screenshots/application.png
    capture-mode: application
    app-pid: ${{ steps.launch.outputs.pid }}
    capture-tree: 'true'
    capture-controls: 'true'
    capture-menus: 'true'
```

ScreenOx produces every source PNG. WinApp remains only for application HWND discovery, accessibility metadata/selectors and explicit ExpandCollapse interaction. This preserves the consolidated JSON schema and existing selectors while removing WinApp from pixel capture. ImageMagick composes individual WGC window frames for application mode and crops control images using screen-space UIA bounds. Each window frame is reused for the controls in a given snapshot. Out-of-frame or failed controls are recorded rather than silently capturing unrelated pixels. Temporary ScreenOx directories and manifests are cleaned up; only the selected PNGs and one consolidated tree JSON are published.

Opt-in menu exploration changes UI state. It expands only visible, enabled UIA menu items that expose ExpandCollapse, waits for a verified change, and collapses each branch. Because menus may be separate popup surfaces, the open-menu images explicitly use ScreenOx desktop capture, restricted to the target application's foreground session and cropped to the window/menu bounds. These are visible-pixel captures, not passive WGC; use only trusted, isolated test desktops. No whole-desktop image is published. If focus cannot be verified or a menu cannot be captured, the action fails with a recorded error. Menu coverage is limited by exposed UIA patterns and configured limits; it never invokes leaf actions.

Artifacts: application.png, application.tree.json, application.controls/ and application.menus/ when requested. Choose a fresh output stem; existing detail directories are refused. Inspect the consolidated coverage and errors before declaring exhaustive results.

## Runners and validation

Supported hosted labels: `windows-2025` and `windows-latest`. An interactive, unlocked desktop and usable WGC surface are required. ScreenOx fails rather than switching focus, using PrintWindow or silently reading a different window. Minimized windows and protected content may not be capturable. Install ScreenOx before launching the app if setup could affect focus; use `setup-screenox: 'false'` when reusing it.

The Notepad smoke workflow checks direct ScreenOx capture, the composite, nonuniform PNG pixels, application/UIA evidence, individual controls and menu interaction. ImageMagick verifies PNG decoding, dimensions and alpha for all images.

VS Code extension CI currently delegates capture to consumer-owned scripts that still invoke WinApp for screenshots and UI actions. Migrate those scripts separately before removing their existing WinApp setup. SHA-pinned callers must opt into the new central revision.
