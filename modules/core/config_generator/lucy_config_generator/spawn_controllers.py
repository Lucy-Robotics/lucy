# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from typing import Sequence

from .controller_names import controllers_to_spawn
from .controller_names import declares_controller_manager

SWITCH_TIMEOUT_S = "10"
CONTROLLER_MANAGER_TIMEOUT_S = "60"


def spawner_command(names: Sequence[str]) -> list[str]:
    return [
        "ros2",
        "run",
        "controller_manager",
        "spawner",
        *names,
        "--switch-timeout",
        SWITCH_TIMEOUT_S,
        "--controller-manager-timeout",
        CONTROLLER_MANAGER_TIMEOUT_S,
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Load and activate every controller a controllers.yaml declares."
    )
    parser.add_argument("controllers_yaml", type=Path)
    parser.add_argument(
        "--skip-torque-enable",
        action="store_true",
        help="leave out the torque controllers, for joints without that interface",
    )
    args = parser.parse_args(argv)
    names = controllers_to_spawn(
        args.controllers_yaml, include_torque_enable=not args.skip_torque_enable
    )
    if not names:
        print(f"no controller declared in {args.controllers_yaml}", file=sys.stderr)
        return 0 if declares_controller_manager(args.controllers_yaml) else 1
    return subprocess.run(spawner_command(names), check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
