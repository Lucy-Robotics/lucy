# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""``python -m lucy_mujoco.stack <robot package> <run dir>``: what the robot runs on."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from lucy_config_generator import backend_stack
from lucy_config_generator.robot_urdf import xacro_command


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
    robot.write(urdf, encoding="utf-8", xml_declaration=True)


def write_simulated_stack(robot_root: Path, run_dir: Path) -> Path:
    backend_stack.write_backend_stack(
        robot_root, "hardware", run_dir, plain_meshes=True
    )
    urdf = run_dir / backend_stack.ROBOT_URDF
    mark_as_simulated(urdf, robot_root)
    return urdf


def main() -> None:
    robot_root, run_dir = (Path(argument).resolve() for argument in sys.argv[1:])
    write_simulated_stack(robot_root, run_dir)


if __name__ == "__main__":
    main()
