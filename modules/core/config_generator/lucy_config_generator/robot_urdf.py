# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Sequence

from .data_dir import resolve_config_dir
from .ensure import ensure_generated
from .robot_paths import robot_description_paths
from .stack_inputs import StackInputs

BACKENDS = ("mock", "gazebo", "hardware")


def xacro_arguments(robot_root: Path, backend: str, inputs: StackInputs) -> list[str]:
    urdf_xacro, base_path = robot_description_paths(robot_root)
    return [
        str(urdf_xacro),
        f"base_path:={base_path.as_posix()}",
        f"use_gazebo_sim:={str(backend == 'gazebo').lower()}",
        f"use_mock_hardware:={str(backend == 'mock').lower()}",
        f"controller_config:={inputs.controllers_yaml.as_posix()}",
        *inputs.xacro_mappings(),
    ]


def xacro_command() -> list[str]:
    if shutil.which("xacro") is not None:
        return ["xacro"]
    return [sys.executable, "-m", "xacro"]


def write_robot_urdf(robot_root: Path, backend: str, output: Path) -> None:
    robot_package = robot_root.name
    config_dir = resolve_config_dir(robot_package)
    inputs = StackInputs.generated(
        ensure_generated(config_dir, robot_root, robot_package)
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        *xacro_command(),
        *xacro_arguments(robot_root, backend, inputs),
        "-o",
        str(output),
    ]
    subprocess.run(command, check=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Expand a robot package into a URDF file."
    )
    parser.add_argument("robot_root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--backend", choices=BACKENDS, default="mock")
    args = parser.parse_args(argv)
    write_robot_urdf(args.robot_root.resolve(), args.backend, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
