# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
from typing import Sequence
from xml.sax.saxutils import quoteattr

from .control_files import CONTROLLERS_YAML
from .publish import PublishedFiles
from .robot_paths import robot_description_paths


def xacro_arguments(
    robot_root: Path,
    generated: PublishedFiles,
    ros2_control_xacro: str,
    meshes: Path | None = None,
) -> list[str]:
    _urdf_xacro, base_path = robot_description_paths(robot_root)
    controllers_yaml = generated.folder / CONTROLLERS_YAML
    return [
        f"base_path:={(meshes or base_path).as_posix()}",
        f"controller_config:={controllers_yaml.as_posix()}",
        f"ros2_control_dir:={generated.folder.as_posix()}",
        f"ros2_control_file:={ros2_control_xacro}",
        *generated.joint_limits_args(),
    ]


def xacro_command() -> list[str]:
    if shutil.which("xacro") is not None:
        return ["xacro"]
    return [sys.executable, "-m", "xacro"]


def run_xacro(arguments: list[str], output: Path) -> None:
    result = subprocess.run(
        [*xacro_command(), *arguments, "-o", str(output)],
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"xacro failed on {arguments[0]}: {result.stderr.strip()}")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)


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
    run_xacro([str(source), *arguments], output)


def write_robot_urdf(
    robot_root: Path,
    generated: PublishedFiles,
    ros2_control_xacro: str,
    output: Path,
    meshes: Path | None = None,
) -> None:
    arguments = xacro_arguments(robot_root, generated, ros2_control_xacro, meshes)
    write_urdf(robot_root, arguments, output)
