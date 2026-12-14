# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

import yaml

TORQUE_ENABLE_INTERFACE = "torque_enable"
JOINT_STATE_BROADCASTER = "joint_state_broadcaster"


def _load(controllers_yaml_path: Path) -> dict:
    data = yaml.safe_load(controllers_yaml_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return {}
    return data


def declares_controller_manager(controllers_yaml_path: Path) -> bool:
    return isinstance(_load(controllers_yaml_path).get("controller_manager"), dict)


def torque_enable_controllers(
    controllers_yaml_path: Path,
) -> list[tuple[str, list[str]]]:
    found: list[tuple[str, list[str]]] = []
    for name, body in _load(controllers_yaml_path).items():
        if not isinstance(body, dict):
            continue
        params = body.get("ros__parameters")
        if not isinstance(params, dict):
            continue
        if params.get("interface_name") != TORQUE_ENABLE_INTERFACE:
            continue
        joints = params.get("joints") or []
        found.append((str(name), [str(j) for j in joints]))
    return found


def controllers_to_spawn(
    controllers_yaml_path: Path,
    *,
    include_torque_enable: bool = False,
) -> list[str]:
    data = _load(controllers_yaml_path)
    cm_params = data.get("controller_manager", {}).get("ros__parameters", {})
    if not isinstance(cm_params, dict):
        return []
    names = [name for name in cm_params.keys() if name != "update_rate"]
    if not include_torque_enable:
        torque_names = {
            name for name, _joints in torque_enable_controllers(controllers_yaml_path)
        }
        names = [name for name in names if name not in torque_names]
    if JOINT_STATE_BROADCASTER in names:
        names.remove(JOINT_STATE_BROADCASTER)
        return [JOINT_STATE_BROADCASTER, *names]
    return names
