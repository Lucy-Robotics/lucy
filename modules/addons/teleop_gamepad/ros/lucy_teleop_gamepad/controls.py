# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Sequence

SPEED_STEP = 0.1


def _index(value, action: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{action} must be a non-negative button or axis index")
    return value


def _axis(value, action: str) -> dict:
    if not isinstance(value, dict) or set(value) - {"axis", "invert", "deadzone"}:
        raise ValueError(f"{action} must be an object with axis, invert and deadzone")
    deadzone = value.get("deadzone", 0.05)
    if isinstance(deadzone, bool) or not isinstance(deadzone, (int, float)):
        raise ValueError(f"{action} deadzone must be a number")
    if not 0.0 <= deadzone < 1.0:
        raise ValueError(f"{action} deadzone must be from 0 to below 1")
    return {
        "axis": _index(value.get("axis"), action),
        "invert": bool(value.get("invert", False)),
        "deadzone": float(deadzone),
    }


def checked_controls(data, actions: Sequence[dict]) -> dict:
    if not isinstance(data, dict):
        raise ValueError("controls must be a JSON object")
    unknown = set(data) - {action["action"] for action in actions}
    if unknown:
        raise ValueError(f"unknown action {sorted(unknown)[0]}")
    controls, buttons, axes = {}, {}, {}
    for action in actions:
        name = action["action"]
        value = data.get(name)
        if value is None:
            if action.get("required"):
                raise ValueError(f"{name} must be bound")
            controls[name] = None
        elif action["input"] == "axis":
            controls[name] = _axis(value, name)
            axes[name] = controls[name]["axis"]
        else:
            controls[name] = buttons[name] = _index(value, name)
    _reject_shared(buttons)
    _reject_shared(axes)
    return controls


def parse_controls(
    text: str, controller: str, actions: Sequence[dict], defaults: dict[str, dict]
) -> dict:
    if controller not in defaults:
        raise ValueError(f"unknown controller {controller!r}")
    if not text.strip():
        return defaults[controller]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"controls is not valid JSON: {error}") from None
    return checked_controls(data, actions)


def _reject_shared(bindings: dict[str, int]) -> None:
    seen: dict[int, str] = {}
    for action, index in bindings.items():
        if index in seen:
            raise ValueError(f"{seen[index]} and {action} use the same input {index}")
        seen[index] = action


def held(buttons: Sequence[int], index: int | None) -> bool:
    return index is not None and index < len(buttons) and bool(buttons[index])


def pressed(previous: Sequence[int], buttons: Sequence[int], index: int | None) -> bool:
    return held(buttons, index) and not held(previous, index)


def step_speed_scale(scale: float, steps: int) -> float:
    return round(max(0.0, min(1.0, scale + steps * SPEED_STEP)), 2)


def settings_files(robot: str, environ=os.environ) -> tuple[Path, Path]:
    base = environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    # Not teleop_gamepad.json: its joy_node indices would bind the deadman to another button.
    shared_before = Path(base) / "lucy" / "gamepad.json"
    return Path(base) / "lucy" / "gamepad" / f"{robot}.json", shared_before


def load_settings(
    path: Path, actions: Sequence[dict], defaults: dict[str, dict]
) -> tuple[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    controller = data["controller"]
    return controller, parse_controls(
        json.dumps(data["controls"]), controller, actions, defaults
    )


def save_settings(path: Path, controller: str, controls: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    settings = {"controller": controller, "controls": controls}
    path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
