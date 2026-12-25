# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Write what the simulated robot runs on: URDF, controllers, bridge and cameras."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from typing import Sequence
from xml.sax.saxutils import quoteattr

from lucy_config_generator.backend_stack import CONTROLLERS_YAML
from lucy_config_generator.backend_stack import ROBOT_URDF
from lucy_config_generator.backend_stack import write_rsp_params
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.generated_files import GeneratedFiles
from lucy_config_generator.robot_paths import robot_description_paths
from lucy_config_generator.robot_urdf import run_xacro
from lucy_config_generator.sim_meshes import ensure_sim_meshes
import yaml

from .cameras import sim_camera_topics
from .robot import load_robot_gazebo
from .robot import RobotGazebo
from .robot import RobotNotSimulated

ROBOT_XACRO = "gazebo_robot.xacro"
BRIDGE_YAML = "gazebo_bridge.yaml"
CAMERAS_YAML = "cameras.yaml"


def robot_xacro(
    robot_root: Path, robot: RobotGazebo, generated: GeneratedFiles
) -> str:
    """Return the bare description, its simulation physics and the Gazebo plugins."""
    urdf_xacro, _base_path = robot_description_paths(robot_root)
    parts = (
        urdf_xacro,
        robot.physics_xacro,
        generated.ros2_control_dir / "gazebo.xacro",
    )
    includes = "".join(
        f"  <xacro:include filename={quoteattr(path.as_posix())}/>\n" for path in parts
    )
    return (
        '<?xml version="1.0"?>\n'
        '<robot xmlns:xacro="http://wiki.ros.org/xacro" '
        f"name={quoteattr(robot_root.name)}>\n{includes}</robot>\n"
    )


def xacro_arguments(
    robot_root: Path, generated: GeneratedFiles, controllers_yaml: Path
) -> list[str]:
    _urdf_xacro, base_path = robot_description_paths(robot_root)
    # Gazebo cannot read the compressed meshes of the repo.
    meshes = ensure_sim_meshes(robot_root.name, robot_root) or base_path
    arguments = [
        f"base_path:={meshes.as_posix()}",
        f"controller_config:={controllers_yaml.as_posix()}",
    ]
    if generated.joint_limits is not None:
        arguments.append(f"joint_limits_file:={generated.joint_limits.as_posix()}")
    return arguments


def write_stack(robot_root: Path, run_dir: Path) -> None:
    robot = load_robot_gazebo(robot_root)
    generated = ensure_generated(
        resolve_config_dir(robot_root.name), robot_root, robot_root.name
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    controllers_yaml = run_dir / CONTROLLERS_YAML
    shutil.copyfile(generated.controllers_yaml, controllers_yaml)
    shutil.copyfile(generated.ros2_control_dir / BRIDGE_YAML, run_dir / BRIDGE_YAML)
    write_rsp_params(run_dir, use_sim_time=True)

    source = {}
    if generated.source_yaml is not None:
        source = yaml.safe_load(generated.source_yaml.read_text(encoding="utf-8"))
    cameras = [list(topics) for topics in sim_camera_topics(source)]
    (run_dir / CAMERAS_YAML).write_text(yaml.safe_dump(cameras), encoding="utf-8")

    xacro = run_dir / ROBOT_XACRO
    xacro.write_text(robot_xacro(robot_root, robot, generated), encoding="utf-8")
    run_xacro(
        [str(xacro), *xacro_arguments(robot_root, generated, controllers_yaml)],
        run_dir / ROBOT_URDF,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("robot_root", type=Path)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args(argv)
    try:
        write_stack(args.robot_root.resolve(), args.run_dir)
    except RobotNotSimulated as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
