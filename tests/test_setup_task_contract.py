"""Contract tests for the Go Task composite and its hosted runner smoke matrix."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)


def test_task_action_contract():
    action = load("actions/setup-task/action.yml")
    assert action["runs"]["using"] == "composite"
    assert action["inputs"]["version"]["default"] == "3.55.0"
    assert action["inputs"]["cache"]["default"] == "true"
    assert action["outputs"]["version"]["value"] == "${{ steps.plan.outputs.version }}"
    steps = action["runs"]["steps"]
    assert any(s.get("uses", "").startswith("actions/cache@") for s in steps)
    assert not any("go-task/setup-task@" in s.get("uses", "") for s in steps)
    for os, checksum, shell in (
        ("Linux", "sha256sum", "bash"),
        ("Windows", "Get-FileHash", "pwsh"),
    ):
        step = next(s for s in steps if s.get("if") == f"runner.os == '{os}'")
        assert step["shell"] == shell
        assert checksum in step["run"]
        assert "task_checksums.txt" in step["run"]
        assert "GITHUB_PATH" in step["run"]
        assert "--version" in step["run"]
    assert steps[-1]["name"] == "Verify Task on PATH"


def test_smoke_matrix_and_real_task_execution():
    workflow = load(".github/workflows/setup-task-smoke.yml")
    assert workflow["permissions"] == {"contents": "read"}
    assert "workflow_call" in workflow["on"] and "workflow_dispatch" in workflow["on"]
    job = workflow["jobs"]["smoke"]
    assert job["strategy"]["matrix"]["runner"] == [
        "ubuntu-latest", "ubuntu-slim", "windows-2022", "windows-2025", "windows-latest"
    ]
    assert job["strategy"]["fail-fast"] == "false"
    steps = job["steps"]
    installs = [s for s in steps if s.get("uses") == "./actions/setup-task"]
    assert [s["with"]["cache"] for s in installs] == ["false", "true"]
    assert any("task --taskfile" in s.get("run", "") for s in steps)
