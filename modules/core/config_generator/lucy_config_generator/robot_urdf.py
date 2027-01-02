# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
from typing import Sequence
from xml.sax.saxutils import quoteattr

from .robot_paths import robot_description_paths
from .stack_inputs import StackInputs


def xacro_arguments(
    robot_root: Path, backend: str, inputs: StackInputs, meshes: Path | None = None
) -> list[str]:
    _urdf_xacro, base_path = robot_description_paths(robot_root)
    return [
        f"base_path:={(meshes or base_path).as_posix()}",
        f"use_mock_hardware:={str(backend == 'emulator').lower()}",
        f"controller_config:={inputs.controllers_yaml.as_posix()}",
        *inputs.xacro_mappings(),
    ]


def xacro_command() -> list[str]:
    if shutil.which("xacro") is not None:
        return ["xacro"]
    return [sys.executable, "-m", "xacro"]


def write_urdf(
    robot_root: Path,
    arguments: list[str],
    output: Path,
    extra_parts: Sequence[Path] = (),
) -> None:
    """Name the robot after its folder: two descriptions can carry the same name."""
    urdf_xacro, _base_path = robot_description_paths(robot_root)
    includes = "".join(
        f"  <xacro:include filename={quoteattr(path.as_posix())}/>\n"
        for path in (urdf_xacro, *extra_parts)
    )
    source = output.with_suffix(".xacro")
    source.write_text(
        '<?xml version="1.0"?>\n'
        '<robot xmlns:xacro="http://wiki.ros.org/xacro" '
        f"name={quoteattr(robot_root.name)}>\n{includes}</robot>\n",
        encoding="utf-8",
    )
    command = [*xacro_command(), str(source), *arguments, "-o", str(output)]
    subprocess.run(command, check=True)


def write_robot_urdf(
    robot_root: Path,
    backend: str,
    inputs: StackInputs,
    output: Path,
    meshes: Path | None = None,
) -> None:
    write_urdf(robot_root, xacro_arguments(robot_root, backend, inputs, meshes), output)
