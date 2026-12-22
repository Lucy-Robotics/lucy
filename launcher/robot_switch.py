"""Robot package and backend switches requested by the control panel (lucy_robot_select node)."""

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


def backend_packages(state):
    return [p for p in state.packages if p.choice == "backend"]


def take_robot_request(state):
    """Tick the robot the panel asked for; return it when the stack must restart."""
    path = select_request_file()
    try:
        robot = path.read_text(encoding="utf-8").strip()
        path.unlink()
    except OSError:
        return None
    pkg = next((p for p in state._robot_packages() if p.requires_pkg == robot), None)
    if pkg is None or pkg.selected:
        return None
    state._enable_with_deps(pkg)
    return pkg


def take_backend_request(state):
    path = select_backend_file()
    try:
        fresh = time.time() - path.stat().st_mtime <= REQUEST_STALE_S
        backend = path.read_text(encoding="utf-8").strip()
        path.unlink()
    except OSError:
        return None
    pkg = next((p for p in backend_packages(state) if p.id == backend), None)
    if not fresh or pkg is None or pkg.selected:
        return None
    state._enable_with_deps(pkg)
    return pkg
