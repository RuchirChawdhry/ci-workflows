"""Contracts for the central reusable CI foundation and selective routing."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)


def test_selective_routing_and_always_running_gate():
    workflow = load(".github/workflows/selective-ci.yml")
    assert {"pull_request", "push", "workflow_dispatch"} <= set(workflow["on"])
    jobs = workflow["jobs"]
    assert jobs["detect"]["runs-on"] == "ubuntu-slim"
    assert workflow["permissions"]["pull-requests"] == "read"
    assert jobs["detect"]["outputs"]["full"].find("outcome != 'success'") >= 0
    filters = load(".github/ci-paths.yml")
    for group in ("node", "task", "release", "foundation"):
        assert group in filters
        assert jobs[group]["needs"] == "detect"
        assert "'shared'" in jobs[group]["if"]
        assert "'true'" in jobs[group]["if"]
        assert jobs[group]["uses"].startswith("./.github/workflows/")
        assert "workflow_call" in load(jobs[group]["uses"][2:])["on"]
    assert jobs["selective-gate"]["if"] == "always()"
    assert "pull_request" in load(".github/workflows/self-test.yml")["on"]


def test_node_cache_and_evidence():
    setup = load("actions/setup-node/action.yml")
    assert setup["inputs"]["node-version"]["default"] == "24"
    assert setup["inputs"]["cache"]["default"] == "true"
    cache = next(s for s in setup["runs"]["steps"] if s.get("id") == "cache")
    for key in ("runner.os", "runner.arch", "node-version", "manager-version", "lock-digest"):
        assert key in cache["with"]["key"]
    assert "node_modules" not in cache["with"]["path"]
    node = load(".github/workflows/node-ci.yml")
    assert any(s.get("uses") == "$/actions/setup-node" for s in node["jobs"]["quality"]["steps"])
    evidence = load("actions/upload-evidence/action.yml")
    assert set(evidence["outputs"]) == {"artifact-id", "artifact-url", "artifact-digest"}
    assert evidence["runs"]["steps"][0]["with"]["include-hidden-files"] == "false"
    assert evidence["inputs"]["if-no-files-found"]["default"] == "error"


def test_yq_pinned_and_release_create_only():
    action = load("actions/setup-yq/action.yml")
    assert action["inputs"]["version"]["default"] == "4.54.3"
    script = action["runs"]["steps"][0]["run"]
    assert "sha256sum --check" in script
    assert "Custom version requires sha256" in script
    release = load("actions/publish-release/action.yml")
    assert release["inputs"]["checksum"]["default"] == "verify"
    source = (ROOT / "actions/publish-release/publish.sh").read_text()
    assert "gh release create" in source
    assert "gh release edit" not in source
    assert "gh release upload" not in source
    assert "diff -u" in source and "pull_request_target" in source
    smoke = load(".github/workflows/central-foundation-smoke.yml")
    assert smoke["jobs"]["portable-yq"]["strategy"]["matrix"]["runner"] == [
        "ubuntu-latest", "ubuntu-slim", "windows-2022", "windows-2025", "windows-latest"
    ]
    assert smoke["permissions"] == {"contents": "read"}
    assert all(s["with"]["dry-run"] == "true" for s in smoke["jobs"]["release-dry-run"]["steps"] if s.get("uses") == "./actions/publish-release")
