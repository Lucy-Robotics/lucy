from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / "workflows"


def jobs(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))["jobs"]


def test_a_ticket_goes_to_review_only_after_the_agents():
    after_ci = jobs("after-ci.yml")
    check = f"{jobs('ci.yml')['after-ci']['name']} / {after_ci['ai-review']['name']}"
    assert set(after_ci["ai-review"]["needs"]) == {"reviewer", "fixer"}
    assert after_ci["openproject"]["needs"] == "ai-review"
    for sync in (after_ci["openproject"], jobs("openproject-sync.yml")["sync"]):
        assert sync["with"]["required_check"] == check
