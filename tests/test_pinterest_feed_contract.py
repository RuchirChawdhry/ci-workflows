from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return yaml.load((ROOT / path).read_text(), Loader=yaml.BaseLoader)


def test_reusable_workflow_is_read_only_and_uploads_verified_feed():
    workflow = load(".github/workflows/pinterest-rss.yml")
    assert workflow["permissions"] == {"contents": "read"}
    assert "workflow_call" in workflow["on"]
    steps = workflow["jobs"]["pinterest"]["steps"]
    assert steps[1]["uses"] == "$/actions/pinterest-feed"
    assert steps[1]["with"]["output-path"].startswith(steps[2]["with"]["path"])
    assert steps[2]["with"]["if-no-files-found"] == "error"


def test_astro_pinterest_is_opt_in_and_before_site_packaging():
    workflow = load(".github/workflows/pages-astro.yml")
    assert workflow["on"]["workflow_call"]["inputs"]["pinterest"]["default"] == "false"
    steps = workflow["jobs"]["build"]["steps"]
    pin = next(s for s in steps if s.get("uses") == "$/actions/pinterest-feed")
    assert pin["if"] == "${{ inputs.pinterest }}"
    assert pin["with"]["output-path"] == "${{ inputs.site-path }}/public/pinterest.rss"
    assert steps.index(pin) < next(i for i, s in enumerate(steps) if s.get("uses", "").startswith("withastro/action@"))
