# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .data_dir import backend_dir_for
from .generate import load_control_inputs
from .generate import render_controllers_yaml
from .generate import render_ros2_control_xacro
from .publish import publish
from .publish import PublishedFiles
from .rendering import jinja_env
from .robot_paths import robot_description_paths

CONTROLLERS_YAML = "controllers.yaml"


def ensure_control_files(
    source_text: str,
    config_dir: Path,
    package_root: Path,
    *,
    backend: str,
    package_dir: Path,
    ros2_control_xacro: str,
) -> PublishedFiles:
    urdf_xacro, base_path = robot_description_paths(package_root)
    template = f"{ros2_control_xacro}.j2"

    def render(source: Path, output_dir: Path, xacro_args: Sequence[str]) -> None:
        inputs = load_control_inputs(source, urdf_xacro, base_path, xacro_args)
        env = jinja_env(package_dir / "templates")
        texts = {
            ros2_control_xacro: render_ros2_control_xacro(
                inputs.data, inputs.board_ids, inputs.urdf_limits, env, template
            ),
            CONTROLLERS_YAML: render_controllers_yaml(
                inputs.data, inputs.board_ids, inputs.extra_joints, env
            ),
        }
        for name, text in texts.items():
            (output_dir / name).write_text(text, encoding="utf-8")

    return publish(
        backend_dir_for(config_dir, backend),
        source_text=source_text,
        package_root=package_root,
        provider_dir=package_dir,
        outputs=(ros2_control_xacro, CONTROLLERS_YAML),
        render=render,
    )
