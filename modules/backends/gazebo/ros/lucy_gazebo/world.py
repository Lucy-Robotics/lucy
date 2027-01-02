# Copyright 2026-2027 Lucy Robotics Team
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
# The window: the scene alone, seen from the external camera of the robot.
WINDOW = """
<gui fullscreen="0">
  <plugin filename="MinimalScene" name="MinimalScene">
    <gz-gui>
      <property type="bool" key="showTitleBar">false</property>
      <property type="string" key="state">docked</property>
    </gz-gui>
    <engine>ogre2</engine>
    <scene>ambient</scene>
    <ambient_light>0.4 0.4 0.4</ambient_light>
    <background_color>0.8 0.8 0.8</background_color>
    <camera_pose/>
  </plugin>
</gui>
"""
# Each one opens a panel with its description, unless it is given no room.
WINDOW_PLUGINS = ("GzSceneManager", "InteractiveViewControl", "SelectEntities")
NO_PANEL = """
<gz-gui>
  <property key="resizable" type="bool">false</property>
  <property key="width" type="double">5</property>
  <property key="height" type="double">5</property>
  <property key="state" type="string">floating</property>
  <property key="showTitleBar" type="bool">false</property>
</gz-gui>
"""


def render_world(source: Path, robot: RobotGazebo) -> str:
    root = ET.parse(source).getroot()
    pose = root.find("./world/model[@name='camera']/pose")
    physics = root.find(f"./world/plugin[@name='{PHYSICS_PLUGIN}']")
    if pose is None or physics is None:
        raise ValueError(f"{source}: needs a `camera` model and the physics plugin")
    pose.text = " ".join(f"{value:g}" for value in robot.camera_pose)
    window = ET.fromstring(WINDOW)
    window.find(".//camera_pose").text = pose.text
    for name in WINDOW_PLUGINS:
        plugin = ET.SubElement(window, "plugin", filename=name, name=name)
        plugin.append(ET.fromstring(NO_PANEL))
    root.find("world").insert(0, window)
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
