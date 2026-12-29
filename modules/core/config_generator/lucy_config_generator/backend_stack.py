# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from typing import Sequence

import yaml

from .data_dir import resolve_config_dir
from .ensure import ensure_generated
from .robot_urdf import write_robot_urdf
from .sim_meshes import ensure_sim_meshes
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


def write_backend_stack(
    robot_root: Path, backend: str, run_dir: Path, *, plain_meshes: bool = False
) -> None:
    robot_package = robot_root.name
    inputs = StackInputs.generated(
        ensure_generated(resolve_config_dir(robot_package), robot_root, robot_package)
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    meshes = ensure_sim_meshes(robot_package, robot_root) if plain_meshes else None
    write_robot_urdf(robot_root, backend, inputs, run_dir / ROBOT_URDF, meshes)
    shutil.copyfile(inputs.controllers_yaml, run_dir / CONTROLLERS_YAML)
    write_rsp_params(run_dir, use_sim_time=False)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write the URDF and controllers.yaml a backend stack runs on."
    )
    parser.add_argument("robot_root", type=Path)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--backend", choices=BACKENDS, required=True)
    parser.add_argument(
        "--plain-meshes",
        action="store_true",
        help="point at the original meshes, for a simulator that cannot read those of the repo",
    )
    args = parser.parse_args(argv)
    write_backend_stack(
        args.robot_root.resolve(),
        args.backend,
        args.run_dir,
        plain_meshes=args.plain_meshes,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
