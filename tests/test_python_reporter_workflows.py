"""Contract checks for reusable pytest CI, Ruff and reporter evidence workflows."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    # Read the actual reusable workflow, preserving the YAML on key.
    return yaml.load((ROOT / ".github/workflows" / (name + ".yml")).read_text(), Loader=yaml.BaseLoader)


def test_pytest_merged_workflow_uses_uv_groups_and_preserves_benchmarks():
    workflow = load("python-pytest")
    inputs = workflow["on"]["workflow_call"]["inputs"]
    # matrix-json is optional; empty string means single run
    assert inputs["matrix-json"]["default"] == ""
    assert inputs["python-version"]["default"] == "3.13"
    assert inputs["pytest-major"]["default"] == "9"
    job = workflow["jobs"]["tests"]
    assert job["runs-on"] == "ubuntu-slim"
    assert job["strategy"]["fail-fast"] == "false"
    include = job["strategy"]["matrix"]["include"]
    assert "fromJSON(inputs.matrix-json)" in include
    assert "inputs.python-version" in include
    assert "inputs.pytest-major" in include
    commands = "\n".join(s.get("run", "") for s in job["steps"])
    assert 'sync_args=(--python "$PYTHON_VERSION" --extra "$TEST_EXTRA")' in commands
    assert 'sync_args+=(--group "pytest-$PYTEST_MAJOR")' in commands
    assert 'uv sync "${sync_args[@]}"' in commands
    assert inputs["use-pytest-group"]["default"] == "false"
    assert "SpecifierSet" in commands
    assert "uv pip" not in commands
    assert "EXPECTED_PYTEST" in commands and "EXPECTED_PYTHON" in commands
    assert any(s.get("uses") == "$/actions/upload-evidence" for s in job["steps"])


def test_autofix_has_guarded_write_and_shared_quality():
    workflow = load("python-ruff-autofix")
    inputs = workflow["on"]["workflow_call"]["inputs"]
    assert inputs["unsafe-fixes"]["default"] == "false"
    job = workflow["jobs"]["autofix"]
    assert job["permissions"] == {"contents": "write", "actions": "write"}
    assert "'push'" in job["if"] and "'workflow_dispatch'" in job["if"]
    commands = "\n".join(s.get("run", "") for s in job["steps"])
    assert "git ls-remote" in commands and "git push origin" in commands
    assert "--force" not in commands
    assert "DISPATCH_WORKFLOWS" in commands
    ruff = workflow["jobs"]["ruff"]
    assert ruff["runs-on"] == "ubuntu-slim"
    assert any(s.get("uses") == "$/actions/python-checks" for s in ruff["steps"])


def test_reporter_evidence_and_default_branch_guard():
    for name, job_name in (("python-reporter-baseline", "compare"), ("python-terminal-gallery", "capture")):
        workflow = load(name)
        assert workflow["permissions"] == {"contents": "read"}
        assert workflow["on"]["workflow_call"]["inputs"]["reporters-json"]["required"] == "true"
        job = workflow["jobs"][job_name]
        assert job["strategy"]["matrix"]["reporter"] == "${{ fromJSON(inputs.reporters-json) }}"
        assert job["strategy"]["fail-fast"] == "false"
        assert all(j["runs-on"] == "ubuntu-slim" for j in workflow["jobs"].values())
        assert any(s.get("uses") == "$/actions/upload-evidence" and s["if"] == "always()" for s in job["steps"])
    gallery = load("python-terminal-gallery")
    assert gallery["on"]["workflow_call"]["inputs"]["publish"]["default"] == "false"
    assert gallery["jobs"]["assemble"]["needs"] == "capture"
    publish = gallery["jobs"]["publish"]
    assert publish["needs"] == "assemble"
    assert publish["permissions"] == {"contents": "write"}
    assert "github.event.repository.default_branch" in publish["if"]
    assert "inputs.publish" in publish["if"]
