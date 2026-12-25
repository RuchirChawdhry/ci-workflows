"""Validate shared profiles and exercise the guarded merge loop with a fake GitHub CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    """Read workflow YAML without interpreting GitHub's on key as a boolean."""
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)


def test_profiles_and_inventory():
    """Every enrolled repository receives one native, ungrouped configuration."""
    inventory = load(".github/dependabot-sync.yml")
    assert inventory
    for repo, files in inventory.items():
        assert repo.startswith("RuchirChawdhry/")
        assert len(files) == 1
        assert files[0]["dest"] == ".github/dependabot.yml"
        assert (ROOT / files[0]["source"]).is_file()
    for path in (ROOT / "dependabot").glob("*.yml"):
        config = load(path.relative_to(ROOT))
        assert config["version"] == "2"
        for update in config["updates"]:
            assert update["schedule"]["cronjob"] == "0 0 * * *"
            assert update["open-pull-requests-limit"] == "1"
            assert update["cooldown"]["default-days"] == "7"
            assert "groups" not in update
            assert "multi-ecosystem-group" not in update


def test_workflows_are_central_and_fail_closed():
    """Never write direct sync commits or run PR code with privileged credentials."""
    sync = load(".github/workflows/sync-dependabot.yml")
    steps = sync["jobs"]["sync"]["steps"]
    action = next(s for s in steps if s.get("uses", "").startswith("raven-actions/repo-files-sync@"))
    assert action["with"]["SKIP_PR"] == "false"
    assert action["with"]["DELETE_ORPHANED"] == "false"
    assert action["with"]["OVERWRITE_EXISTING_PR"] == "true"
    auto = load(".github/workflows/dependabot-automerge.yml")
    assert auto["on"]["workflow_call"]["inputs"]["dry-run"]["default"] == "true"
    assert auto["permissions"] == {}
    assert all("checkout" not in s.get("uses", "") for s in auto["jobs"]["reconcile"]["steps"])
    maintenance = load(".github/workflows/dependabot-maintenance.yml")
    assert maintenance["jobs"]["reconcile"]["uses"] == "./.github/workflows/dependabot-automerge.yml"


# Feed the actual Bash loop deterministic API responses, never credentials or live PRs.
MOCK = r'''
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
case = os.environ["CASE"]
with Path(os.environ["CALL_LOG"]).open("a") as f:
    f.write(json.dumps(args) + "\n")

def emit(value, status=0):
    print(json.dumps(value))
    sys.exit(status)

if args[:2] == ["api", "repos/example/library"]:
    emit({"archived": False, "disabled": False, "allow_auto_merge": True,
          "allow_squash_merge": True, "default_branch": "main"})
if args[:3] == ["api", "--paginate", "--slurp"]:
    emit([[{"number": 1, "user": {"login": "human" if case == "human" else "dependabot[bot]"},
            "draft": False, "head": {"sha": "a" * 40, "repo": {"full_name": "example/library"}}}]])
if args[:2] == ["api", "repos/example/library/rules/branches/main"]:
    emit([] if case == "no-rules" else [{"type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": case != "non-strict",
        "required_status_checks": [{"context": "test"}, {"context": "build"}]}}])
if args[:2] == ["pr", "checks"]:
    states = {"fail": ("FAILURE", "fail"), "pending": ("IN_PROGRESS", "pending"),
              "skipped": ("SKIPPED", "skipping")}
    state, bucket = states.get(case, ("SUCCESS", "pass"))
    checks = [{"name": "test", "state": state, "bucket": bucket}]
    if case != "missing":
        checks.append({"name": "build", "state": "SUCCESS", "bucket": "pass"})
    emit(checks, 1 if case == "fail" else 8 if case == "pending" else 0)
if args[:2] == ["api", "repos/example/library/pulls/1"]:
    print("b" * 40 if case == "stale" else "a" * 40)
    sys.exit(0)
if args[:2] == ["api", "repos/example/library/labels/agent-ready"]:
    emit({"name": "agent-ready"})
if args[:2] in (["pr", "merge"], ["pr", "edit"]):
    sys.exit(0)
sys.exit("Unexpected gh command: " + repr(args))
'''


@pytest.mark.skipif(sys.platform == "win32", reason="workflow targets ubuntu-slim runners")
@pytest.mark.parametrize(
    "case,dry_run,handoff,merge,label",
    [
        ("pass", "false", "true", True, False),
        ("pass", "true", "true", False, False),
        ("fail", "false", "true", False, True),
        ("fail", "false", "false", False, False),
        ("fail", "true", "true", False, False),
        ("pending", "false", "true", False, False),
        ("skipped", "false", "true", False, False),
        ("missing", "false", "true", False, False),
        ("stale", "false", "true", False, False),
        ("no-rules", "false", "true", False, False),
        ("non-strict", "false", "true", False, False),
        ("human", "false", "true", False, False),
    ],
)
def test_reconcile(case, dry_run, handoff, merge, label, tmp_path):
    """Only validated current Dependabot commits merge; only failures request an agent."""
    executable = tmp_path / "gh"
    executable.write_text(f"#!{sys.executable}\n" + MOCK)
    executable.chmod(0o755)
    log = tmp_path / "calls.jsonl"
    script = load(".github/workflows/dependabot-automerge.yml")["jobs"]["reconcile"]["steps"][-1]["run"]
    result = subprocess.run(
        ["bash", "-c", script],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "CASE": case,
             "CALL_LOG": str(log), "OWNER": "example", "REPOSITORIES": "library",
             "DRY_RUN": dry_run, "AGENT_HANDOFF": handoff},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    merges = [call for call in calls if call[:2] == ["pr", "merge"]]
    labels = [call for call in calls if call[:2] == ["pr", "edit"]]
    assert bool(merges) == merge
    assert bool(labels) == label
    if merge:
        assert "--match-head-commit" in merges[0]
        assert merges[0][-1] == "a" * 40
        assert "--admin" not in merges[0]
