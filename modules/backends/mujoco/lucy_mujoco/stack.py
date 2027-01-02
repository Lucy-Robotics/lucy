# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Write what the robot simulated in MuJoCo runs on: URDF, controllers and their source."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from typing import Sequence
import xml.etree.ElementTree as ET

from lucy_config_generator.robot_urdf import write_robot_urdf
from lucy_config_generator.robot_urdf import xacro_command
from lucy_config_generator.run_folder import ROBOT_URDF
from lucy_config_generator.run_folder import staged_run_folder
from lucy_config_generator.sim_meshes import ensure_sim_meshes
from lucy_config_generator.stack_command import run_stack_command
from lucy_config_generator.stack_command import StackRequest
from lucy_hardware.generated import ensure_hardware_files
from lucy_hardware.generated import HARDWARE_XACRO


def self_collide_tags(robot_root: Path) -> list[ET.Element]:
    # Only these tags: the file also fixes the base to a world link, which the real robot lacks.
    physics = robot_root / "gazebo/physics.xacro"
    if not physics.is_file():
        return []
    expanded = subprocess.run(
        [*xacro_command(), str(physics)], check=True, stdout=subprocess.PIPE
    ).stdout
    return ET.fromstring(expanded).findall("gazebo[self_collide]")


def mark_as_simulated(urdf: Path, robot_root: Path) -> None:
    """Add what sets this URDF apart from the real robot's, whose plugin it shares."""
    robot = ET.parse(urdf)
    capabilities = robot.find("lucy_capabilities")
    if capabilities is None:
        capabilities = ET.SubElement(robot.getroot(), "lucy_capabilities")
    # Read by isSimulated() of the panel and by the client registry.
    capabilities.set("simulated", "true")
    # The extension MuJoCo defines for URDF.
    extension = ET.SubElement(robot.getroot(), "mujoco")
    # MuJoCo keeps only the collision shapes of a URDF by default.
    ET.SubElement(extension, "compiler", discardvisual="false")
    robot.getroot().extend(self_collide_tags(robot_root))
    for tag in robot.iterfind("lucy_object[@mesh]"):
        tag.set("mesh", f"file://{robot_root / 'description' / tag.get('mesh')}")
    robot.write(urdf, encoding="utf-8", xml_declaration=True)


def write_stack(request: StackRequest) -> None:
    robot_root = request.robot_root
    meshes = ensure_sim_meshes(robot_root.name, robot_root)
    generated = ensure_hardware_files(
        request.source_text, request.config_dir, robot_root
    )
    with staged_run_folder(request, generated, use_sim_time=False) as staging:
        urdf = staging / ROBOT_URDF
        write_robot_urdf(robot_root, generated, HARDWARE_XACRO, urdf, meshes)
        mark_as_simulated(urdf, robot_root)


def main(argv: Sequence[str] | None = None) -> int:
    return run_stack_command(__doc__, write_stack, argv)


if __name__ == "__main__":
    sys.exit(main())
