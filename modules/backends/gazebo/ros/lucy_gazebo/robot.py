# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""What a robot package tells the Gazebo backend: its ``gazebo/`` folder."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

FOLDER = "gazebo"


class RobotNotSimulated(RuntimeError):
    """The robot package has nothing for Gazebo, or something it cannot use."""


@dataclass(frozen=True)
class RobotGazebo:

    physics_xacro: Path
    camera_pose: tuple[float, ...]
    physics_engine: str | None = None


def load_robot_gazebo(robot_root: Path) -> RobotGazebo:
    physics = robot_root / FOLDER / "physics.xacro"
    settings = robot_root / FOLDER / "gazebo.yaml"
    missing = [path.name for path in (physics, settings) if not path.is_file()]
    if missing:
        raise RobotNotSimulated(
            f"{robot_root.name} cannot run in Gazebo: its {FOLDER}/ folder lacks "
            f"{' and '.join(missing)} (docs/adding_robot_packages.md)"
        )
    data = yaml.safe_load(settings.read_text(encoding="utf-8"))
    pose = data.get("camera_pose") if isinstance(data, dict) else None
    if not isinstance(pose, list) or len(pose) != 6:
        raise RobotNotSimulated(
            f"{settings}: camera_pose must be [x, y, z, roll, pitch, yaw]"
        )
    return RobotGazebo(
        physics_xacro=physics,
        camera_pose=tuple(float(value) for value in pose),
        physics_engine=data.get("physics_engine"),
    )
