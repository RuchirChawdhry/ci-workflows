"""Contract for a single-version reusable pytest job."""
from pathlib import Path

import yaml


# A non-matrix workflow stops on its first failing step.
def test_single_pytest_workflow():
    path = Path(__file__).resolve().parents[1] / ".github/workflows/python-pytest.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    job = workflow["jobs"]["tests"]
    assert job["runs-on"] == "ubuntu-slim"
    assert "strategy" not in job
    assert "matrix." not in path.read_text(encoding="utf-8")
    names = [step.get("name") for step in job["steps"]]
    assert "Test" in names and "Reporter smoke" in names
    assert names.index("Test") < names.index("Reporter smoke")
    assert not any(step.get("continue-on-error") for step in job["steps"])
