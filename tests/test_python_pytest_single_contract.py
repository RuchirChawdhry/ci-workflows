"""Contract for the merged single/matrix reusable pytest job."""
from pathlib import Path

import yaml


def test_pytest_workflow_supports_single_and_matrix_modes():
    path = Path(__file__).resolve().parents[1] / ".github/workflows/python-pytest.yml"
    text = path.read_text(encoding="utf-8")
    workflow = yaml.load(text, Loader=yaml.BaseLoader)
    inputs = workflow["on"]["workflow_call"]["inputs"]

    # matrix-json is optional; empty means single run using python-version/pytest-major
    assert inputs["matrix-json"]["default"] == ""
    assert inputs["python-version"]["default"] == "3.13"
    assert inputs["pytest-major"]["default"] == "9"

    job = workflow["jobs"]["tests"]
    assert job["runs-on"] == "ubuntu-slim"
    assert job["strategy"]["fail-fast"] == "false"

    # Matrix include conditionally falls back to a single-entry array
    include = job["strategy"]["matrix"]["include"]
    assert "fromJSON(inputs.matrix-json)" in include
    assert "inputs.python-version" in include
    assert "inputs.pytest-major" in include

    # Steps reference matrix.python / matrix.pytest (not inputs directly)
    assert "matrix.python" in text
    assert "matrix.pytest" in text

    names = [step.get("name") for step in job["steps"]]
    assert "Test" in names and "Reporter smoke" in names
    assert names.index("Test") < names.index("Reporter smoke")
    assert not any(step.get("continue-on-error") for step in job["steps"])
