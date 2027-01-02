# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import os
from pathlib import Path

from lucy_config_generator.control_files import CONTROLLERS_YAML
from lucy_config_generator.data_dir import CONFIG_DIR_ENV
from lucy_config_generator.definition import generation_source
from lucy_config_generator.joint_limits import JOINT_LIMITS_FILE
from lucy_config_generator.publish import SOURCE_FILE


def config_dir_or_env(value: str) -> Path | None:
    chosen = str(value).strip() or os.environ.get(CONFIG_DIR_ENV, "").strip()
    return Path(chosen).expanduser().resolve() if chosen else None


def existing_files(
    controllers_yaml: Path, ros2_control_file: str, *, mock: bool
) -> dict:
    folder = controllers_yaml.parent
    limits = folder / JOINT_LIMITS_FILE
    args = [f"ros2_control_dir:={folder.as_posix()}"]
    if limits.is_file():
        args.append(f"joint_limits_file:={limits.as_posix()}")
    return {
        "controllers_yaml": controllers_yaml,
        "ros2_control_file": ros2_control_file
        or ("emulator.xacro" if mock else "hardware.xacro"),
        "generated_xacro_args": tuple(args),
        "source_yaml": folder / SOURCE_FILE,
    }


def backend_files(config_dir: Path, package_root: Path, *, mock: bool) -> dict:
    if mock:
        from lucy_emulator.generated import EMULATOR_XACRO as xacro
        from lucy_emulator.generated import ensure_emulator_files as ensure_files
    else:
        from lucy_hardware.generated import ensure_hardware_files as ensure_files
        from lucy_hardware.generated import HARDWARE_XACRO as xacro
    source_text = generation_source(config_dir, package_root, package_root.name)
    files = ensure_files(source_text, config_dir, package_root)
    return {
        "controllers_yaml": files.folder / CONTROLLERS_YAML,
        "ros2_control_file": xacro,
        "generated_xacro_args": (
            f"ros2_control_dir:={files.folder.as_posix()}",
            *files.joint_limits_args(),
        ),
        "source_yaml": files.source_yaml,
    }
