"""Verify WinApp integration with native Windows Notepad, not a synthetic form."""
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[1]
def load(path):
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)
def test_winapp_action_contract():
    a = load("actions/capture-screenshot/action.yml")
    assert a["runs"]["using"] == "composite"
    assert set(a["outputs"]) == {"path", "hwnd", "tree-path", "menus-path", "controls-path"}
    assert any(s.get("uses", "").startswith("microsoft/setup-WinAppCli@") for s in a["runs"]["steps"])
    script = (ROOT / "actions/capture-screenshot/capture.ps1").read_text()
    assert "$env:TARGET_HWND" in script and "$env:TARGET_PID" in script
    assert "ui screenshot -w $handle --output $temporary" in script

def test_smoke_runs_actual_notepad_on_three_windows_runners():
    wf = load(".github/workflows/capture-screenshot-smoke.yml")
    assert wf["permissions"] == {"contents": "read"}
    steps = wf["jobs"]["smoke"]["steps"]
    assert wf["jobs"]["smoke"]["strategy"]["matrix"]["runner"] == [
        "windows-2022", "windows-2025", "windows-latest"
    ]
    launch = next(s for s in steps if s.get("name") == "Launch actual Windows Notepad")
    assert "System32/notepad.exe" in launch["run"]
    assert "Start-Process" in launch["run"] and "WindowStyle Hidden" not in launch["run"]
    assert "winapp ui screenshot -w $env:NOTEPAD_HWND" in next(
        s for s in steps if s.get("name") == "Direct WinApp screenshot of Notepad"
    )["run"]
    capture = next(s for s in steps if s.get("id") == "capture")
    assert capture["with"]["window-hwnd"] == "${{ env.NOTEPAD_HWND }}"
    assert capture["with"]["app-pid"] == "${{ env.NOTEPAD_PID }}"
    assert "GetPixel" in next(s for s in steps if s.get("name") == "Verify actual Notepad image pixels")["run"]
    assert not (ROOT / "tests/fixtures/foreground-screenshot/show.ps1").exists()

def test_optional_control_and_menu_capture():
    a = load("actions/capture-screenshot/action.yml")
    for name in ("capture-tree", "capture-controls", "capture-menus"):
        assert a["inputs"][name]["default"] == "false"
    source = (ROOT / "actions/capture-screenshot/capture-details.ps1").read_text()
    assert "Save-MenuImage" not in source
    assert "GetFileNameWithoutExtension($Output)" in source
    for marker in ("ui inspect -a $app --depth $TreeDepth --json", "Capture-Controls", "--action expand", "--action collapse", "$stem.tree.json"):
        assert marker in source
    details = next(s for s in load(".github/workflows/capture-screenshot-smoke.yml")["jobs"]["smoke"]["steps"] if s.get("id") == "details")
    assert details["with"]["capture-mode"] == "application"
    assert details["with"]["capture-controls"] == "true"
    assert details["with"]["capture-menus"] == "true"
