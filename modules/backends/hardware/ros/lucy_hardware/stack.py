# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Write what the real robot runs on: URDF, controllers and their source."""

from __future__ import annotations

import sys
from typing import Sequence

from lucy_config_generator.run_folder import write_control_stack
from lucy_config_generator.stack_command import run_stack_command
from lucy_config_generator.stack_command import StackRequest

from .generated import ensure_hardware_files
from .generated import HARDWARE_XACRO
from .limits import require_calibrated_limits


def write_stack(request: StackRequest) -> None:
    generated = ensure_hardware_files(
        request.source_text, request.config_dir, request.robot_root
    )
    require_calibrated_limits(request.source_text, generated, HARDWARE_XACRO)
    write_control_stack(request, generated, HARDWARE_XACRO)


def main(argv: Sequence[str] | None = None) -> int:
    return run_stack_command(__doc__, write_stack, argv)


if __name__ == "__main__":
    sys.exit(main())
