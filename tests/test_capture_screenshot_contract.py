"""Verify ScreenOx integration with native Windows Notepad, not a synthetic form."""
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[1]
def load(path):
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)
def test_screenox_action_contract():
    a = load("actions/capture-screenshot/action.yml")
    assert a["runs"]["using"] == "composite"
    assert set(a["outputs"]) == {"path", "hwnd", "tree-path", "menus-path", "controls-path"}
    setup = next(s for s in a["runs"]["steps"] if s.get("name") == "Install ScreenOx from NuGet")
    assert setup["if"] == "inputs.setup-screenox == 'true'"
    assert "install-screenox.ps1" in setup["run"]
    install = (ROOT / "actions/capture-screenshot/install-screenox.ps1").read_text()
    assert "dotnet tool install ScreenOx --version" in install
    assert "$version = '0.5.0'" in install
    assert "dotnet --list-sdks" in install and "dotnet --list-runtimes" in install
    assert "setup-dotnet" not in str(a)
    ui_setup = next(s for s in a["runs"]["steps"] if s.get("uses", "").startswith("microsoft/setup-WinAppCli@"))
    assert "inputs.capture-mode == 'application'" in ui_setup["if"]
    assert "inputs.capture-controls == 'true'" in ui_setup["if"]
    script = (ROOT / "actions/capture-screenshot/capture.ps1").read_text()
    assert "$env:TARGET_HWND" in script and "$env:TARGET_PID" in script
    assert "Get-ScreenOxFrame $screenox $handle" in script
    assert "Save-ScreenOxApplication $frames $temporary" in script
    helper = (ROOT / "actions/capture-screenshot/screenox-capture.ps1").read_text()
    assert "capture window $hex --out $folder --format png" in helper
    assert "manifest.Mode -ne 'wgc'" in helper
    assert "manifest.TargetHandle -ne $hex" in helper
    assert "ui screenshot" not in script + helper
    assert "verify-image.ps1" in script
    assert "GetPixel" not in script
    assert "sampleLocations" not in script

def test_smoke_runs_actual_notepad_on_preinstalled_dotnet_10_runners():
    wf = load(".github/workflows/capture-screenshot-smoke.yml")
    assert wf["permissions"] == {"contents": "read"}
    steps = wf["jobs"]["smoke"]["steps"]
    assert wf["jobs"]["smoke"]["strategy"]["matrix"]["runner"] == [
        "windows-2025", "windows-latest"
    ]
    launch = next(s for s in steps if s.get("name") == "Launch actual Windows Notepad")
    assert "System32/notepad.exe" in launch["run"]
    assert "Start-Process" in launch["run"] and "WindowStyle Hidden" not in launch["run"]
    assert "screenox capture window $query" in next(
        s for s in steps if s.get("name") == "Direct ScreenOx tree and screenshot of Notepad"
    )["run"]
    capture = next(s for s in steps if s.get("id") == "capture")
    assert capture["with"]["window-hwnd"] == "${{ env.NOTEPAD_HWND }}"
    assert capture["with"]["app-pid"] == "${{ env.NOTEPAD_PID }}"
    assert capture["with"]["setup-screenox"] == "false"
    assert "setup-dotnet" not in str(wf)
    verify = next(s for s in steps if s.get("name") == "Verify actual Notepad image pixels")["run"]
    assert "verify-image.ps1 -Path $file -RequireNonUniform" in verify
    assert "GetPixel" not in verify and "HashSet" not in verify
    assert any(s.get("name") == "Verify ImageMagick toolchain" for s in steps)
    assert not (ROOT / "tests/fixtures/foreground-screenshot/show.ps1").exists()

def test_optional_control_and_menu_capture():
    a = load("actions/capture-screenshot/action.yml")
    for name in ("capture-tree", "capture-controls", "capture-menus"):
        assert a["inputs"][name]["default"] == "false"
    source = (ROOT / "actions/capture-screenshot/capture-details.ps1").read_text()
    assert "ui screenshot" not in source
    assert "Get-ScreenOxMenuFrame" in source
    assert "GetCaptureBounds($hwnd)" in source
    assert "Save-ScreenOxCrop" in source
    assert "Get-ScreenOxFrame" in source
    assert "Split-Path -LeafBase $Output" in source
    for marker in ("ui inspect -a $app --depth $TreeDepth --json", "Capture-Controls", "--action expand", "--action collapse", "$stem.tree.json"):
        assert marker in source
    details = next(s for s in load(".github/workflows/capture-screenshot-smoke.yml")["jobs"]["smoke"]["steps"] if s.get("id") == "details")
    assert details["with"]["capture-mode"] == "application"
    assert details["with"]["capture-controls"] == "true"
    assert details["with"]["capture-menus"] == "true"

def test_imagemagick_handles_image_validation():
    script = (ROOT / "actions/capture-screenshot/verify-image.ps1").read_text()
    assert "Get-Command magick" in script
    assert "identify -format '%m %w %h'" in script
    assert "'%[fx:mean.a]'" in script
    assert "'%k'" in script
    assert "GetPixel" not in script
    details = (ROOT / "actions/capture-screenshot/capture-details.ps1").read_text()
    helper = (ROOT / "actions/capture-screenshot/screenox-capture.ps1").read_text()
    assert "verify-image.ps1" in helper
    assert "capture desktop --monitor all" in helper
    assert "$owner -ne $AppProcessId" in helper
    assert "Drawing.Image" not in details and "Drawing.Bitmap" not in details
