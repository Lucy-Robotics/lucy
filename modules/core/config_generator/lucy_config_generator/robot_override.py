# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from copy import deepcopy
from typing import Any

EXTENDS_KEY = "extends"
ACTUATORS_KEY = "actuators"
EVERY_ACTUATOR = "*"


def _refuse_unknown(keys: Any, known: Any, where: str) -> None:
    unknown = sorted(str(key) for key in set(keys) - set(known))
    if unknown:
        raise ValueError(f"{where}: the extended robot has no {', '.join(unknown)}")


def _changed(base: Any, change: Any, where: str) -> Any:
    if not isinstance(base, dict):
        return deepcopy(change)
    if not isinstance(change, dict):
        raise ValueError(f"{where}: must be a mapping")
    _refuse_unknown(change, base, where)
    changes = {
        key: _changed(base[key], value, f"{where}.{key}")
        for key, value in change.items()
    }
    return {**base, **changes}


def _changed_actuators(rows: list[dict[str, Any]], changes: Any) -> list[dict]:
    if not isinstance(changes, dict):
        raise ValueError(
            f"{ACTUATORS_KEY}: must map an actuator id, or '*', to changes"
        )
    _refuse_unknown(
        changes, [EVERY_ACTUATOR, *(row["id"] for row in rows)], ACTUATORS_KEY
    )
    keys = {key: None for row in rows for key in row}
    for actuator, change in changes.items():
        _changed(keys, change, f"{ACTUATORS_KEY}.{actuator}")
    common = changes.get(EVERY_ACTUATOR, {})
    return [deepcopy({**row, **common, **changes.get(row["id"], {})}) for row in rows]


def extended_robot(override: Any) -> str:
    base = override.get(EXTENDS_KEY) if isinstance(override, dict) else None
    if not isinstance(base, str) or not base.strip():
        raise ValueError(f"{EXTENDS_KEY}: must name the robot package to extend")
    return base.strip()


def overridden_definition(base: dict[str, Any], override: dict[str, Any]) -> dict:
    changes = {key: value for key, value in override.items() if key != EXTENDS_KEY}
    actuators = changes.pop(ACTUATORS_KEY, {})
    definition = _changed(base, changes, "root")
    rows = _changed_actuators(base[ACTUATORS_KEY], actuators)
    return {**definition, ACTUATORS_KEY: rows}
