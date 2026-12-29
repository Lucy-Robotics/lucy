"""Tests for how install.py surfaces the progress of a long install."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

import install  # noqa: E402


def test_run_command_leaves_child_stdio_inherited(monkeypatch):
    """Capturing a child would hide git/ssh passphrase and host-key prompts,
    and would stop git and pixi reporting their own progress."""
    seen = {}

    def fake_run(command, cwd=None, check=False, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(install.subprocess, "run", fake_run)
    install.default_run_command(["git", "clone", "x", "y"])

    assert not {"stdout", "stderr", "stdin"} & set(seen)


def test_run_command_streams_child_output_live(capfd):
    install.default_run_command([sys.executable, "-c", "print('live output')"])
    assert "live output" in capfd.readouterr().out


def test_run_command_announcement_is_flushed(capfd):
    """The announcement flushes the whole stdout buffer, so log lines written
    before it stay in order ahead of the child's output when piped."""
    install.default_run_command([sys.executable, "-c", "pass"])
    assert "--- Running:" in capfd.readouterr().out


def test_setup_firmware_toolchain_skips_when_env_set(monkeypatch):
    calls = []

    def record(project_root, args, run_command, env="full"):
        calls.append(args)
        return 0

    monkeypatch.setenv("LUCY_SKIP_FIRMWARE_SETUP", "1")
    monkeypatch.setattr(install, "pixi_run", record)
    install.setup_firmware_toolchain("/tmp/ws", lambda *a, **k: 0, log=lambda m: None)
    assert calls == []


def test_setup_firmware_toolchain_runs_pixi_task(monkeypatch):
    calls = []

    def record(project_root, args, run_command, env="full"):
        calls.append(args)
        return 0

    monkeypatch.delenv("LUCY_SKIP_FIRMWARE_SETUP", raising=False)
    monkeypatch.setattr(install, "pixi_run", record)
    install.setup_firmware_toolchain("/tmp/ws", lambda *a, **k: 0, log=lambda m: None)
    assert calls == [["run", "firmware-setup"]]


def test_build_workspace_sets_up_firmware_toolchain_before_colcon(monkeypatch):
    calls = []

    def record(project_root, args, run_command, env="full"):
        calls.append(args)
        return 0

    monkeypatch.delenv("LUCY_SKIP_FIRMWARE_SETUP", raising=False)
    monkeypatch.setattr(install, "pixi_run", record)
    monkeypatch.setattr(install, "ensure_macos_linker", lambda *a, **k: None)
    monkeypatch.setattr(install, "build_local_realsense_optional", lambda *a, **k: None)
    install.build_workspace("/tmp/ws", lambda *a, **k: 0, log=lambda m: None)
    assert calls.index(["run", "firmware-setup"]) < calls.index(["run", "ros-build"])


def test_install_complete_names_the_modules_and_ends_on_the_start_command():
    text = install.install_complete(["core", "hardware"], "lucy", fancy=False)
    lines = text.strip().splitlines()
    assert lines[0] == "Install complete."
    assert "core, hardware" in text and "lucy doctor" in text
    assert lines[-1].split() == ["Start", "Lucy", "lucy"]
    assert "\x1b[" not in text and "✔" not in text


def test_install_complete_in_a_terminal_is_coloured_with_a_tick():
    text = install.install_complete(["core"], "lucy", fancy=True)
    assert "✔ Lucy is installed" in text and "\x1b[1;36mlucy\x1b[0m" in text
