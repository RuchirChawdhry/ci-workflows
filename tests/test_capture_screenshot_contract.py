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
    assert set(action["outputs"]) == {"path", "hwnd"}
    setup = next(s for s in action["runs"]["steps"] if "uses" in s)
    assert setup["uses"] == "microsoft/setup-WinAppCli@9288bd0729bd3f71e2ed1b9eb247dc91470b824e"
    assert setup["with"]["version"] == "v0.8.0"
    script = (ROOT / "actions/capture-screenshot/capture.ps1").read_text()
    assert "GetForegroundWindow()" in script
    assert "ui screenshot -w $handle --capture-screen --output $temporary" in script
    assert "$env:EXPECTED_TITLE" in script
    assert "[Drawing.Image]::FromFile($temporary)" in script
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
    verify = next(s for s in steps if s["name"] == "Verify screenshot content")
    assert "GetPixel" in verify["run"]
    assert "CAPTURE_HWND" in verify["run"]
    assert (ROOT / "tests/fixtures/foreground-screenshot/show.ps1").is_file()
