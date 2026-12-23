"""Robot package and backend switches requested by the control panel (lucy_robot_select node)."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

from .constants import REPO_ROOT

REQUEST_STALE_S = 15.0


def _request_file(env: str, name: str) -> Path:
    override = os.environ.get(env)
    if override:
        return Path(override)
    uid = getattr(os, "getuid", lambda: 0)()
    return Path(tempfile.gettempdir()) / f"{name}.{uid}"


def select_request_file() -> Path:
    return _request_file("LUCY_SELECT_ROBOT_FILE", "lucy_select_robot")


def select_backend_file() -> Path:
    return _request_file("LUCY_SELECT_BACKEND_FILE", "lucy_select_backend")


def stop_request_file() -> Path:
    return _request_file("LUCY_STOP_FILE", "lucy_stop")


def restart_request_file() -> Path:
    return _request_file("LUCY_RESTART_FILE", "lucy_restart")


def request_restart() -> None:
    restart_request_file().write_text(str(REPO_ROOT), encoding="utf-8")


def backend_packages(state):
    return [p for p in state.packages if p.choice == "backend"]


def _take(path: Path) -> str | None:
    """Remove a request file and return its text, None when there is none or it is stale."""
    try:
        fresh = time.time() - path.stat().st_mtime <= REQUEST_STALE_S
        text = path.read_text(encoding="utf-8").strip()
        path.unlink()
    except OSError:
        return None
    return text if fresh else None


def _tick(state, pkg):
    if pkg is None or pkg.selected:
        return None
    state._enable_with_deps(pkg)
    return pkg


def take_robot_request(state):
    """Tick the robot the panel asked for; return it when the stack must restart."""
    robot = _take(select_request_file())
    return _tick(state, next((p for p in state._robot_packages() if p.requires_pkg == robot), None))


def take_backend_request(state):
    backend = _take(select_backend_file())
    return _tick(state, next((p for p in backend_packages(state) if p.id == backend), None))


def take_stop_request():
    return _take(stop_request_file()) is not None


def take_restart_request():
    path = restart_request_file()
    try:
        if Path(path.read_text(encoding="utf-8").strip()) != REPO_ROOT:
            return False
    except OSError:
        return False
    return _take(path) is not None
