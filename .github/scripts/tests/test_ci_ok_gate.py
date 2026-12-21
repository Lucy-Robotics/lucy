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


def run_ci_ok(results, event):
    return subprocess.run(
        ["bash", "-c", ci_ok_script()],
        env={**os.environ, "RESULTS": results, "EVENT": event},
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
