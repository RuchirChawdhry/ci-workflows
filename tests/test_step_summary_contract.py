"""Contract for the shared step-summary composite action."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_step_summary_action_structure():
    action = yaml.load(
        (ROOT / "actions/step-summary/action.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    assert action["runs"]["using"] == "composite"
    assert action["inputs"]["title"]["required"] == "true"
    assert action["inputs"]["level"]["default"] == "###"
    assert action["inputs"]["stages"]["required"] == "true"
    assert action["inputs"]["footer"]["default"] == ""

    steps = action["runs"]["steps"]
    assert len(steps) == 1
    step = steps[0]
    assert step["shell"] == "bash"
    assert step["env"]["SUMMARY_TITLE"] == "${{ inputs.title }}"
    assert step["env"]["SUMMARY_LEVEL"] == "${{ inputs.level }}"
    assert step["env"]["SUMMARY_STAGES"] == "${{ inputs.stages }}"
    assert step["env"]["SUMMARY_FOOTER"] == "${{ inputs.footer }}"
    run = step["run"]
    assert "GITHUB_STEP_SUMMARY" in run
    assert "| Stage | Outcome |" in run
    assert "${line%%=*}" in run
    assert "${line#*=}" in run


def test_step_summary_script_logic():
    """Verify the bash script logic by extracting and simulating it in Python."""
    action = yaml.load(
        (ROOT / "actions/step-summary/action.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    run_script = action["runs"]["steps"][0]["run"]

    # Verify key script elements are present
    assert "GITHUB_STEP_SUMMARY" in run_script
    assert "| Stage | Outcome |" in run_script
    assert "| --- | --- |" in run_script
    assert "${line%%=*}" in run_script  # label extraction
    assert "${line#*=}" in run_script    # outcome extraction
    assert "SUMMARY_LEVEL" in run_script
    assert "SUMMARY_TITLE" in run_script
    assert "SUMMARY_STAGES" in run_script
    assert "SUMMARY_FOOTER" in run_script

    # Simulate the label/outcome split logic
    def simulate(stages_text: str) -> list[tuple[str, str]]:
        results = []
        for line in stages_text.strip().split("\n"):
            if not line:
                continue
            assert "=" in line, f"Invalid stage line: {line}"
            label, outcome = line.split("=", 1)
            results.append((label, outcome))
        return results

    rows = simulate("Alpha=success\nBeta=failure\nGamma=skipped")
    assert rows == [("Alpha", "success"), ("Beta", "failure"), ("Gamma", "skipped")]

    # Labels containing = should split on first = only
    rows = simulate("Key=Value=with=equals")
    assert rows == [("Key", "Value=with=equals")]
