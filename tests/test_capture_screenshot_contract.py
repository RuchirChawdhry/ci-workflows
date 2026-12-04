"""Contract for the Windows foreground screenshot composite."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)


def test_capture_uses_pinned_winapp_and_foreground_handle():
    action = load("actions/capture-screenshot/action.yml")
    assert action["runs"]["using"] == "composite"
    assert action["inputs"]["setup-winapp"]["default"] == "true"
    assert set(action["outputs"]) == {"path", "hwnd", "tree-path", "menus-path", "controls-path"}
    setup = next(s for s in action["runs"]["steps"] if "uses" in s)
    assert setup["uses"] == "microsoft/setup-WinAppCli@9288bd0729bd3f71e2ed1b9eb247dc91470b824e"
    assert setup["with"]["version"] == "v0.8.0"
    script = (ROOT / "actions/capture-screenshot/capture.ps1").read_text()
    assert "GetForegroundWindow()" in script
    assert "$env:TARGET_HWND" in script and "$env:TARGET_PID" in script
    assert "ui screenshot -w $handle --output $temporary" in script
    assert "ui screenshot -w $handle --capture-screen --output $temporary" in script
    assert "$env:EXPECTED_TITLE" in script
    assert "[Drawing.Image]::FromFile($temporary)" in script
    assert "WinApp returned a transparent PNG" in script
    assert "[IO.File]::Move($temporary, $output, $true)" in script


def test_smoke_checks_real_foreground_window_and_pixels():
    workflow = load(".github/workflows/capture-screenshot-smoke.yml")
    assert workflow["permissions"] == {"contents": "read"}
    job = workflow["jobs"]["smoke"]
    assert job["strategy"]["matrix"]["runner"] == [
        "windows-2022", "windows-2025", "windows-latest"
    ]
    steps = job["steps"]
    capture = next(s for s in steps if s.get("uses") == "./actions/capture-screenshot")
    assert capture["with"]["expected-title"] == "Central CI Foreground Screenshot Fixture"
    assert capture["with"]["setup-winapp"] == "false"
    assert capture["with"]["window-hwnd"] == "${{ env.FIXTURE_HWND }}"
    assert capture["with"]["app-pid"] == "${{ env.FIXTURE_PID }}"
    verify = next(s for s in steps if s.get("name") == "Verify screenshot content")
    assert "GetPixel" in verify["run"]
    assert "CAPTURE_HWND" in verify["run"]
    assert (ROOT / "tests/fixtures/foreground-screenshot/show.ps1").is_file()

def test_optional_application_tree_and_menu_contract():
    action = load("actions/capture-screenshot/action.yml")
    inputs = action["inputs"]
    assert inputs["capture-mode"]["default"] == "foreground"
    assert inputs["capture-tree"]["default"] == "false"
    assert inputs["capture-menus"]["default"] == "false"
    script = (ROOT / "actions/capture-screenshot/capture.ps1").read_text()
    assert "GetWindowThreadProcessId" in script
    assert 'ui screenshot -a "$appProcessId"' in script
    details = (ROOT / "actions/capture-screenshot/capture-details.ps1").read_text()
    assert "ui inspect -a $app --depth $TreeDepth --json" in details
    assert "--action expand" in details and "--action collapse" in details
    assert "--action invoke" not in details and "ui click" not in details
    assert "hasMoreChildren" in details and "$stem.tree.json" in details
    assert "manifest.json" not in details and ".tree.txt" not in details
    assert inputs["capture-controls"]["default"] == "false"
    assert inputs["control-limit"]["default"] == "0"
    assert "Capture-Controls" in details
    assert "Get-RelativeImage" in details
    assert "controlCoverage" in details and "snapshots" in details
    assert "Save-EvidenceImage $file" in details
    workflow = load(".github/workflows/capture-screenshot-smoke.yml")
    capture = next(s for s in workflow["jobs"]["smoke"]["steps"] if s.get("id") == "details")
    assert capture["with"]["capture-mode"] == "application"
    assert capture["with"]["capture-tree"] == "true"
    assert capture["with"]["capture-menus"] == "true"
    assert capture["with"]["capture-controls"] == "true"
