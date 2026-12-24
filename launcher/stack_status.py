"""Core readiness written for the control panel (relayed by the lucy_robot_select node)."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from .robot_switch import backend_packages
from .state import get_pkg_status

_last_written = None
_written_at = 0.0
REFRESH_S = 5.0


def stack_status_file() -> Path:
    override = os.environ.get("LUCY_STACK_STATUS_FILE")
    if override:
        return Path(override)
    uid = getattr(os, "getuid", lambda: 0)()
    return Path(tempfile.gettempdir()) / f"lucy_stack_status.{uid}"


def stack_status(state) -> dict | None:
    core = state.get_by_id("core")
    if core is None:
        return None
    status = get_pkg_status(core)
    robot = next((p.requires_pkg for p in state._robot_packages() if p.selected), "")
    backends = backend_packages(state)
    stage = core.stage if status in ("loading", "calibration", "failed") else None
    result = {
        "robot": robot,
        "backend": next((p.id for p in backends if p.selected), ""),
        "backends": [p.id for p in backends],
        "status": status,
        "ready": status == "running",
        "index": stage["index"] if stage else 0,
        "total": stage["total"] if stage else 0,
        "label": stage["label"] if stage else status.capitalize(),
    }
    if status in ("calibration", "failed"):
        result["reason"] = (stage or {}).get("reason", "")
    return result


def write_stack_status(state) -> None:
    global _last_written, _written_at
    status = stack_status(state)
    now = time.monotonic()
    if status is None or (status == _last_written and now - _written_at < REFRESH_S):
        return
    try:
        stack_status_file().write_text(json.dumps(status), encoding="utf-8")
    except OSError:
        return
    _last_written, _written_at = status, now


def clear_stack_status() -> None:
    """Drop the file so a dead launcher's last stage is never relayed."""
    global _last_written
    _last_written = None
    stack_status_file().unlink(missing_ok=True)
