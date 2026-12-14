import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ci_panel_e2e_test


def test_stack_starts_in_the_pixi_environment_the_test_runs_in(monkeypatch):
    launched = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **_: launched.append(args))
    monkeypatch.setenv("PIXI_ENVIRONMENT_NAME", "minimal")

    ci_panel_e2e_test.start("core backend:=gazebo")

    command = launched[0] if isinstance(launched[0], str) else " ".join(map(str, launched[0]))
    assert "run -e minimal core backend:=gazebo" in command
