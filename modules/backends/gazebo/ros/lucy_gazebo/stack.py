# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Write what the simulated robot runs on: URDF, controllers, bridge and cameras."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys
from typing import Sequence

from lucy_config_generator.control_files import CONTROLLERS_YAML
from lucy_config_generator.publish import PublishedFiles
from lucy_config_generator.robot_paths import robot_description_paths
from lucy_config_generator.robot_urdf import write_urdf
from lucy_config_generator.run_folder import ROBOT_URDF
from lucy_config_generator.run_folder import staged_run_folder
from lucy_config_generator.sim_meshes import ensure_sim_meshes
from lucy_config_generator.stack_command import run_stack_command
from lucy_config_generator.stack_command import StackRequest

from .generated import BRIDGE_YAML
from .generated import CAMERAS_YAML
from .generated import ensure_gazebo_files
from .generated import GAZEBO_XACRO
from .robot import load_robot_gazebo


def xacro_arguments(
    robot_root: Path, generated: PublishedFiles, controllers_yaml: Path
) -> list[str]:
    _urdf_xacro, base_path = robot_description_paths(robot_root)
    # Gazebo cannot read the compressed meshes of the repo.
    meshes = ensure_sim_meshes(robot_root.name, robot_root) or base_path
    return [
        f"base_path:={meshes.as_posix()}",
        f"controller_config:={controllers_yaml.as_posix()}",
        *generated.joint_limits_args(),
    ]


def write_stack(request: StackRequest) -> None:
    robot_root, run_dir = request.robot_root, request.run_dir
    robot = load_robot_gazebo(robot_root)
    generated = ensure_gazebo_files(request.source_text, request.config_dir, robot_root)
    arguments = xacro_arguments(robot_root, generated, run_dir / CONTROLLERS_YAML)
    with staged_run_folder(request, generated, use_sim_time=True) as staging:
        for name in (BRIDGE_YAML, CAMERAS_YAML):
            shutil.copyfile(generated.folder / name, staging / name)
        write_urdf(
            robot_root,
            arguments,
            staging / ROBOT_URDF,
            extra_parts=(robot.physics_xacro, generated.folder / GAZEBO_XACRO),
        )


def main(argv: Sequence[str] | None = None) -> int:
    return run_stack_command(__doc__, write_stack, argv)


if __name__ == "__main__":
    sys.exit(main())
