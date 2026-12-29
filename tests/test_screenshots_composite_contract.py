from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]

def load(path):
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)

def test_screenshots_composite_defaults_and_installation():
    action = load("actions/screenshots/action.yml")
    assert action["runs"]["using"] == "composite"
    for name, default in [("pull-request", "true"), ("dir-name", "screenshots/"), ("dir-location", "./")]:
        assert action["inputs"][name]["default"] == default
    steps = action["runs"]["steps"]
    assert any("../capture-screenshot/install-screenox.ps1" in s.get("run", "") for s in steps)
    assert "dotnet tool install ScreenOx" in (ROOT / "actions/capture-screenshot/install-screenox.ps1").read_text()
    assert "setup-dotnet" not in str(action)
    scenario = next(s for s in steps if s.get("name") == "Run screenshot scenarios")
    assert scenario["env"]["SCREENSHOT_DIR"] == "${{ steps.prepare.outputs.staging }}"
    assert steps[-1]["if"] == "success() && inputs.pull-request == 'true'"

def test_screenshots_publishes_only_new_pngs_and_never_default_branch():
    source = (ROOT / "actions/screenshots/publish.ps1").read_text()
    assert "$baseSha -ne $head" in source
    assert "-Filter '*.png'" in source
    assert "git --literal-pathspecs add -f -- $target" in source
    assert "git push origin HEAD:main" not in source
    assert "gh pr create" in source
    assert "git diff --cached --quiet" in source
    prepare = (ROOT / "actions/screenshots/prepare.ps1").read_text()
    assert "ReparsePoint" in prepare and "Path]::IsPathRooted" in prepare
    assert "workflow_dispatch" in prepare

def test_smoke_real_notepad_configurable_output_and_no_pr():
    wf = load(".github/workflows/screenshots-composite-smoke.yml")
    assert wf["permissions"] == {"contents": "read"}
    step = next(s for s in wf["jobs"]["smoke"]["steps"] if s.get("id") == "screenshots")
    assert step["uses"] == "./actions/screenshots"
    assert step["with"]["pull-request"] == "false"
    assert "screenox capture window" in step["with"]["capture-command"]
    assert step["with"]["dir-location"] == ".artifacts/generated/"
    assert step["with"]["dir-name"] == "visual evidence/"
