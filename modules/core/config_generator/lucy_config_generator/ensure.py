# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import yaml

from .data_dir import generated_dir_for
from .definition import generation_source
from .generate import generate
from .generated_files import generated_files
from .generated_files import GeneratedFiles
from .publish import publish
from .robot_paths import robot_description_paths
from .schema import resolve_generated_files
from .stamp import package_files

PROVIDER_FILES = ("ensure.py", "templates/ros2_control.xacro.j2")


def ensure_generated(
    config_dir: Path, package_root: Path, robot_package: str = ""
) -> GeneratedFiles:
    source_text = generation_source(
        config_dir, package_root, robot_package or package_root.name
    )
    return ensure_generated_from(source_text, config_dir, package_root)


def ensure_generated_from(
    source_text: str, config_dir: Path, package_root: Path
) -> GeneratedFiles:
    data = yaml.safe_load(source_text)
    if not isinstance(data, dict):
        raise ValueError("YAML root must be a mapping")
    names = resolve_generated_files(data)
    urdf_xacro, base_path = robot_description_paths(package_root)

    def render(source: Path, output_dir: Path, xacro_args: Sequence[str]) -> None:
        generate(
            input_yaml=source,
            urdf_xacro=urdf_xacro,
            base_path=base_path,
            output_dir=output_dir,
            targets={"ros2_control", "controllers"},
            boards_filter=None,
            xacro_args=xacro_args,
        )

    publish(
        generated_dir_for(config_dir),
        source_text=source_text,
        package_root=package_root,
        provider_files=package_files(Path(__file__).resolve().parent, *PROVIDER_FILES),
        outputs=(names["ros2_control_xacro"], names["controllers_yaml"]),
        render=render,
    )
    return generated_files(config_dir, names)
