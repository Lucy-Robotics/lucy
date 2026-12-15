import io
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ci_panel_e2e_test


def fake_process(output: str):
    return lambda args, **_: SimpleNamespace(args=args, stdout=io.StringIO(output), poll=lambda: None)


def test_stack_starts_in_the_pixi_environment_the_test_runs_in(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", fake_process(""))
    monkeypatch.setenv("PIXI_ENVIRONMENT_NAME", "minimal")

    args = ci_panel_e2e_test.start("core backend:=gazebo").args

    command = args if isinstance(args, str) else " ".join(map(str, args))
    assert "run -e minimal core backend:=gazebo" in command


def test_a_dead_stack_process_fails_the_wait_at_once(monkeypatch):
    died = "[ERROR] [gazebo-9]: process has died [pid 1, exit code 139]\n"
    monkeypatch.setattr(ci_panel_e2e_test, "deaths", [])
    monkeypatch.setattr(ci_panel_e2e_test, "port_open", lambda _port: False)
    monkeypatch.setattr(subprocess, "Popen", fake_process("[INFO] started\n" + died))
    core = ci_panel_e2e_test.start("core")
    for _ in range(50):
        if ci_panel_e2e_test.deaths:
            break
        time.sleep(0.01)

    started = time.time()
    with pytest.raises(ci_panel_e2e_test.CheckFailed, match="gazebo-9.*process has died"):
        ci_panel_e2e_test.wait_for_port(9090, {"core": core})
    assert time.time() - started < 1
