# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Write what the emulated robot runs on: URDF, controllers and their source."""

from __future__ import annotations

import sys
from typing import Sequence

from lucy_config_generator.run_folder import write_control_stack
from lucy_config_generator.stack_command import run_stack_command
from lucy_config_generator.stack_command import StackRequest

from .generated import EMULATOR_XACRO
from .generated import ensure_emulator_files


def write_stack(request: StackRequest) -> None:
    generated = ensure_emulator_files(
        request.source_text, request.config_dir, request.robot_root
    )
    write_control_stack(request, generated, EMULATOR_XACRO)


def main(argv: Sequence[str] | None = None) -> int:
    return run_stack_command(__doc__, write_stack, argv)


if __name__ == "__main__":
    sys.exit(main())
