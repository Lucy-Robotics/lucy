import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="bash is the WSL launcher on Windows")


def ci_ok_script():
    workflow = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    return workflow["jobs"]["ci-ok"]["steps"][0]["run"]


def run_ci_ok(results, event, e2e="success"):
    needs = {str(number): {"result": result} for number, result in enumerate(results.split())}
    return subprocess.run(
        ["bash", "-c", ci_ok_script()],
        env={**os.environ, "NEEDS": json.dumps({**needs, "e2e": {"result": e2e}}), "EVENT": event},
        capture_output=True,
    ).returncode


@pytest.mark.parametrize(
    ("results", "event", "expected"),
    [
        ("success success", "push", 0),
        ("success skipped", "pull_request", 0),
        ("success skipped", "push", 1),
        ("success failure", "pull_request", 1),
        ("cancelled success", "push", 1),
    ],
)
def test_ci_ok_only_allows_a_skipped_job_on_a_pull_request(results, event, expected):
    assert run_ci_ok(results, event) == expected


@pytest.mark.parametrize(("e2e", "event", "expected"), [
    ("failure", "pull_request", 1), ("cancelled", "pull_request", 1), ("skipped", "push", 0),
])
def test_a_pull_request_needs_its_end_to_end_tests_and_a_push_has_them_elsewhere(e2e, event, expected):
    assert run_ci_ok("success", event, e2e) == expected
