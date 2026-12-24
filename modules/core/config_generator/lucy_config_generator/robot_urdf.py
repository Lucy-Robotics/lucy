# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

from .robot_paths import robot_description_paths
from .stack_inputs import StackInputs


def xacro_arguments(robot_root: Path, backend: str, inputs: StackInputs) -> list[str]:
    urdf_xacro, base_path = robot_description_paths(robot_root)
    return [
        str(urdf_xacro),
        f"base_path:={base_path.as_posix()}",
        f"use_gazebo_sim:={str(backend == 'gazebo').lower()}",
        f"use_mock_hardware:={str(backend == 'emulator').lower()}",
        f"controller_config:={inputs.controllers_yaml.as_posix()}",
        *inputs.xacro_mappings(),
    ]


def xacro_command() -> list[str]:
    if shutil.which("xacro") is not None:
        return ["xacro"]
    return [sys.executable, "-m", "xacro"]


def write_robot_urdf(
    robot_root: Path, backend: str, inputs: StackInputs, output: Path
) -> None:
    command = [
        *xacro_command(),
        *xacro_arguments(robot_root, backend, inputs),
        "-o",
        str(output),
    ]
    subprocess.run(command, check=True)
