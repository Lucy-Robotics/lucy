# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import asdict
from dataclasses import dataclass
from dataclasses import replace
import json
import os
from pathlib import Path
from typing import Sequence

BUTTON_ACTIONS = ("deadman", "speed_up", "speed_down", "stop", "navigation_toggle")
AXIS_ACTIONS = ("throttle", "steering")
SPEED_STEP = 0.1


@dataclass(frozen=True)
class AxisBinding:
    axis: int
    invert: bool = False
    deadzone: float = 0.05


@dataclass(frozen=True)
class Controls:
    deadman: int
    throttle: AxisBinding
    steering: AxisBinding
    speed_up: int | None = None
    speed_down: int | None = None
    stop: int | None = None
    navigation_toggle: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


# joy_node indices on Linux: xpad (Xbox, F710 in X mode), hid-playstation (DualShock, DualSense).
XBOX_DEFAULTS = Controls(
    deadman=5,
    throttle=AxisBinding(axis=1),
    steering=AxisBinding(axis=3),
    speed_up=3,
    speed_down=2,
    stop=1,
)
PROFILE_DEFAULTS = {
    "xbox": XBOX_DEFAULTS,
    "playstation": replace(XBOX_DEFAULTS, speed_up=2, speed_down=3),
    "generic": XBOX_DEFAULTS,
}


def _index(value, action: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{action} must be a non-negative button or axis index")
    return value


def _axis(value, action: str) -> AxisBinding:
    if not isinstance(value, dict) or set(value) - {"axis", "invert", "deadzone"}:
        raise ValueError(f"{action} must be an object with axis, invert and deadzone")
    deadzone = value.get("deadzone", 0.05)
    if isinstance(deadzone, bool) or not isinstance(deadzone, (int, float)):
        raise ValueError(f"{action} deadzone must be a number")
    if not 0.0 <= deadzone < 1.0:
        raise ValueError(f"{action} deadzone must be from 0 to below 1")
    return AxisBinding(
        axis=_index(value.get("axis"), action),
        invert=bool(value.get("invert", False)),
        deadzone=float(deadzone),
    )


def parse_controls(text: str, controller: str) -> Controls:
    if controller not in PROFILE_DEFAULTS:
        raise ValueError(f"unknown controller {controller!r}")
    if not text.strip():
        return PROFILE_DEFAULTS[controller]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"controls is not valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise ValueError("controls must be a JSON object")
    unknown = set(data) - set(BUTTON_ACTIONS) - set(AXIS_ACTIONS)
    if unknown:
        raise ValueError(f"unknown action {sorted(unknown)[0]}")
    if data.get("deadman") is None:
        raise ValueError("deadman must be bound")
    buttons = {
        action: None if data.get(action) is None else _index(data[action], action)
        for action in BUTTON_ACTIONS
    }
    axes = {action: _axis(data.get(action), action) for action in AXIS_ACTIONS}
    _reject_shared(buttons)
    _reject_shared({action: binding.axis for action, binding in axes.items()})
    return Controls(**buttons, **axes)


def _reject_shared(bindings: dict[str, int | None]) -> None:
    seen: dict[int, str] = {}
    for action, index in bindings.items():
        if index is None:
            continue
        if index in seen:
            raise ValueError(f"{seen[index]} and {action} use the same input {index}")
        seen[index] = action


def held(buttons: Sequence[int], index: int | None) -> bool:
    return index is not None and index < len(buttons) and bool(buttons[index])


def pressed(previous: Sequence[int], buttons: Sequence[int], index: int | None) -> bool:
    return held(buttons, index) and not held(previous, index)


def step_speed_scale(scale: float, steps: int) -> float:
    return round(max(0.0, min(1.0, scale + steps * SPEED_STEP)), 2)


def settings_file(environ=os.environ) -> Path:
    base = environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "lucy" / "teleop_gamepad.json"


def load_settings(path: Path) -> tuple[str, Controls]:
    data = json.loads(path.read_text(encoding="utf-8"))
    controller = data["controller"]
    return controller, parse_controls(json.dumps(data["controls"]), controller)


def save_settings(path: Path, controller: str, controls: Controls) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    settings = {"controller": controller, "controls": controls.to_dict()}
    path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
