# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Write the world of an instance: a world of the backend, set up for the robot."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence
import xml.etree.ElementTree as ET

from .robot import load_robot_gazebo
from .robot import RobotGazebo
from .robot import RobotNotSimulated

WORLD_SDF = "world.sdf"
PHYSICS_PLUGIN = "gz::sim::systems::Physics"


def render_world(source: Path, robot: RobotGazebo) -> str:
    root = ET.parse(source).getroot()
    pose = root.find("./world/model[@name='camera']/pose")
    physics = root.find(f"./world/plugin[@name='{PHYSICS_PLUGIN}']")
    if pose is None or physics is None:
        raise ValueError(f"{source}: needs a `camera` model and the physics plugin")
    pose.text = " ".join(f"{value:g}" for value in robot.camera_pose)
    if robot.physics_engine:
        engine = ET.SubElement(physics, "engine")
        ET.SubElement(engine, "filename").text = robot.physics_engine
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("robot_root", type=Path)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args(argv)
    try:
        text = render_world(args.world, load_robot_gazebo(args.robot_root.resolve()))
    except RobotNotSimulated as error:
        print(error, file=sys.stderr)
        return 1
    args.run_dir.mkdir(parents=True, exist_ok=True)
    (args.run_dir / WORLD_SDF).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
