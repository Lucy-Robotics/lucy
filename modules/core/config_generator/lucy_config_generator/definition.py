# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from .data_dir import definition_file
from .root_blocks import read_root_block
from .root_blocks import set_root_block

DEFINITION_KEY = "definition"
META_KEY = "meta"


def definition_hash(text: str) -> str:
    data = yaml.safe_load(text)
    # Another motor leaves the calibration valid: it must not reseed the robot's files.
    for actuator in _actuators(data):
        actuator.pop("motor", None)
    canonical = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def seeded_text(robot_package: str, text: str) -> str:
    return _stamped(text, robot_package, definition_hash(text))


def _actuators(data: Any) -> list[dict[str, Any]]:
    rows = data.get("actuators") if isinstance(data, dict) else None
    return [row for row in rows or [] if isinstance(row, dict)]


# The control registry reads the active configuration every second.
@lru_cache(maxsize=8)
def with_motors_of(definition_text: str, text: str) -> str:
    """Return ``text`` with the motors that the robot's definition declares."""
    try:
        definition, data = yaml.safe_load(definition_text), yaml.safe_load(text)
    except yaml.YAMLError:
        return text
    motors = {row.get("id"): row.get("motor") for row in _actuators(definition)}
    changed = False
    for actuator in _actuators(data):
        motor = motors.get(actuator.get("id"))
        if motor and actuator.get("motor") != motor:
            actuator["motor"] = motor
            changed = True
    return yaml.safe_dump(data, sort_keys=False) if changed else text


def _stamped(text: str, robot_package: str, definition_id: str) -> str:
    stamp = {"package": robot_package, "hash": definition_id}
    return set_root_block(text, DEFINITION_KEY, stamp)


def generation_source(config_dir: Path, package_root: Path, robot_package: str) -> str:
    active = config_dir / "active.yaml"
    definition = definition_file(package_root)
    if active.is_file():
        active_text = active.read_text(encoding="utf-8")
        if not definition.is_file():
            return active_text
        stamped = read_root_block(active_text, DEFINITION_KEY).get("hash")
        text = definition.read_text(encoding="utf-8")
        if stamped == definition_hash(text):
            return with_motors_of(text, active_text)
        return seeded_text(robot_package, text)
    if definition.is_file():
        return seeded_text(robot_package, definition.read_text(encoding="utf-8"))
    raise FileNotFoundError(
        f"no {active} and no robot definition to seed it "
        f"from ({definition} is missing; rebuild {robot_package}?)"
    )
