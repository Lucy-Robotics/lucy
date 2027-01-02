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

from lucy_config_generator.backend_stack import ROBOT_URDF
from lucy_config_generator.backend_stack import write_rsp_params
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_generator.publish import PublishedFiles
from lucy_config_generator.robot_paths import robot_description_paths
from lucy_config_generator.robot_urdf import write_urdf
from lucy_config_generator.sim_meshes import ensure_sim_meshes
import yaml

from .generated import BRIDGE_YAML
from .generated import CONTROLLERS_YAML
from .generated import ensure_gazebo_files
from .generated import gazebo_bridge_cameras
from .generated import GAZEBO_XACRO
from .robot import load_robot_gazebo
from .robot import RobotNotSimulated

CAMERAS_YAML = "cameras.yaml"


def xacro_arguments(
    robot_root: Path, generated: PublishedFiles, controllers_yaml: Path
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
    generated = ensure_gazebo_files(resolve_config_dir(robot_root.name), robot_root)
    run_dir.mkdir(parents=True, exist_ok=True)
    controllers_yaml = run_dir / CONTROLLERS_YAML
    shutil.copyfile(generated.folder / CONTROLLERS_YAML, controllers_yaml)
    shutil.copyfile(generated.folder / BRIDGE_YAML, run_dir / BRIDGE_YAML)
    write_rsp_params(run_dir, use_sim_time=True)

    source = yaml.safe_load(generated.source_yaml.read_text(encoding="utf-8"))
    cameras = [
        [camera["topic"], camera["compressed_topic"]]
        for camera in gazebo_bridge_cameras(source)
    ]
    (run_dir / CAMERAS_YAML).write_text(yaml.safe_dump(cameras), encoding="utf-8")

    write_urdf(
        robot_root,
        xacro_arguments(robot_root, generated, controllers_yaml),
        run_dir / ROBOT_URDF,
        extra_parts=(robot.physics_xacro, generated.folder / GAZEBO_XACRO),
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
