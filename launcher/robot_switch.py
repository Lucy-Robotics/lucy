"""Robot package and backend switches requested by the control panel (lucy_robot_select node)."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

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


def take_stop_request(state):
    core = state.get_by_id("core")
    if _take(stop_request_file()) is None or core is None or not core.selected:
        return None
    state.toggle("core")
    panel = state.get_by_id("control_panel")
    if panel is not None and panel.selected:
        state.toggle("control_panel")
    return core
