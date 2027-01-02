# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .atomic_write import atomic_write_text
from .limits import urdf_limits_from_config
from .robot_paths import stock_limits_file

JOINT_LIMITS_FILE = "joint_limits.yaml"


def read_stock_limits(path: Path) -> dict[str, tuple[float, float]]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    joints = data.get("joints") if isinstance(data, dict) else None
    if not isinstance(joints, dict):
        return {}
    return {str(j): (float(p[0]), float(p[1])) for j, p in joints.items()}


def joint_limits_text(
    stock: dict[str, tuple[float, float]], data: dict[str, Any]
) -> str:
    limits = dict(stock)
    if "calibration" in data:
        limits.update(urdf_limits_from_config(data))
    return yaml.safe_dump(
        {
            "joints": {
                joint: [float(f"{lo:g}"), float(f"{hi:g}")]
                for joint, (lo, hi) in limits.items()
            }
        },
        sort_keys=False,
        default_flow_style=None,
    )


def write_joint_limits(
    path: Path, package_root: Path, data: dict[str, Any]
) -> list[str]:
    stock = read_stock_limits(stock_limits_file(package_root))
    if not stock:
        path.unlink(missing_ok=True)
        return []
    atomic_write_text(path, joint_limits_text(stock, data))
    return [f"joint_limits_file:={path.as_posix()}"]
