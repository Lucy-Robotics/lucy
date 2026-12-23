# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from typing import Sequence

from .data_dir import resolve_config_dir
from .ensure import ensure_generated
from .robot_paths import complete_robot_root
from .robot_urdf import write_robot_urdf
from .stack_inputs import StackInputs

BACKENDS = ("emulator", "gazebo", "hardware")
ROBOT_URDF = "robot.urdf"
CONTROLLERS_YAML = "controllers.yaml"


def write_backend_stack(robot_root: Path, backend: str, run_dir: Path) -> None:
    robot_package = robot_root.name
    robot_root = complete_robot_root(robot_root)
    inputs = StackInputs.generated(
        ensure_generated(resolve_config_dir(robot_package), robot_root, robot_package)
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    write_robot_urdf(robot_root, backend, inputs, run_dir / ROBOT_URDF)
    shutil.copyfile(inputs.controllers_yaml, run_dir / CONTROLLERS_YAML)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write the URDF and controllers.yaml a backend stack runs on."
    )
    parser.add_argument("robot_root", type=Path)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--backend", choices=BACKENDS, required=True)
    args = parser.parse_args(argv)
    write_backend_stack(args.robot_root.resolve(), args.backend, args.run_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
