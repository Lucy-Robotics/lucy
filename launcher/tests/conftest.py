"""Workspace-root unit tests (launcher helpers, install config)."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

# launcher.constants reads this at import: keep the tests out of the user's ~/.local/state/lucy.
os.environ["XDG_STATE_HOME"] = tempfile.mkdtemp(prefix="lucy-tests-state-")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
os.chdir(ROOT)


# A second backend with its own option: the launcher config only has the emulator.
SECOND_BACKEND = [
    {
        "id": "physics",
        "name": "Physics",
        "type": "modifier",
        "dependencies": ["core"],
        "choice": "backend",
        "command": "backend:=physics",
    },
    {
        "id": "physics_option",
        "name": "Physics option",
        "type": "modifier",
        "dependencies": ["physics"],
        "command": "physics_option:=true",
    },
]


def _launcher_state(monkeypatch, extra=()):
    import json

    from launcher import state as state_module
    from launcher.state import LauncherState

    for tracked in (
        state_module._pkg_stop_times,
        state_module._pkg_start_times,
        state_module._intended_running,
    ):
        tracked.clear()

    config = json.loads((ROOT / "config" / "launcher_config.json").read_text())
    for target, value in {
        "launcher.state.load_state": lambda: {"modifiers": []},
        "launcher.state.get_dev_mode": lambda: False,
        "launcher.state.tmux_window_snapshot": lambda: (set(), {}),
        "launcher.package._ros_pkg_installed": lambda _name: True,
        "launcher.package._pane_exit_status": lambda _pkg_id: None,
        "launcher.package.run_shell_command": lambda *_a, **_k: False,
    }.items():
        monkeypatch.setattr(target, value)

    ids = [package["id"] for package in config["packages"]]
    after_emulator = ids.index("emulator") + 1
    config["packages"][after_emulator:after_emulator] = extra
    return LauncherState(config)


@pytest.fixture
def isolated_state(monkeypatch):
    return _launcher_state(monkeypatch)


@pytest.fixture
def two_backends(monkeypatch):
    return _launcher_state(monkeypatch, SECOND_BACKEND)
