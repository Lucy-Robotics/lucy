# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.control_files import ensure_control_files
from lucy_config_generator.publish import PublishedFiles

EMULATOR_XACRO = "emulator.xacro"

_PACKAGE_DIR = Path(__file__).resolve().parent


def ensure_emulator_files(
    source_text: str, config_dir: Path, package_root: Path
) -> PublishedFiles:
    return ensure_control_files(
        source_text,
        config_dir,
        package_root,
        backend="emulator",
        package_dir=_PACKAGE_DIR,
        ros2_control_xacro=EMULATOR_XACRO,
    )
