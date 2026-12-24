# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

import yaml

from .control_rate import is_fast
from .control_rate import normal_rate_hz
from .control_rate import write_controllers
from .data_dir import resolve_config_dir
from .ensure import ensure_generated
from .robot_urdf import write_robot_urdf
from .stack_inputs import StackInputs

BACKENDS = ("emulator", "hardware")
ROBOT_URDF = "robot.urdf"
CONTROLLERS_YAML = "controllers.yaml"
RSP_YAML = "rsp.yaml"


def write_rsp_params(run_dir: Path, *, use_sim_time: bool) -> None:
    """Write the parameters ``core.rsp@`` starts robot_state_publisher with."""
    params = {
        "robot_state_publisher": {"ros__parameters": {"use_sim_time": use_sim_time}}
    }
    (run_dir / RSP_YAML).write_text(yaml.safe_dump(params), encoding="utf-8")


def write_backend_stack(robot_root: Path, backend: str, run_dir: Path) -> None:
    robot_package = robot_root.name
    inputs = StackInputs.generated(
        ensure_generated(resolve_config_dir(robot_package), robot_root, robot_package)
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    write_robot_urdf(robot_root, backend, inputs, run_dir / ROBOT_URDF)
    rate_hz = None if is_fast(run_dir) else normal_rate_hz(robot_root)
    write_controllers(inputs.controllers_yaml, run_dir / CONTROLLERS_YAML, rate_hz)
    write_rsp_params(run_dir, use_sim_time=False)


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
