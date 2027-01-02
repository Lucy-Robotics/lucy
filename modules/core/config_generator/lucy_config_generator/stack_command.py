# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
from typing import Callable
from typing import Sequence

import jinja2
import yaml

from .data_dir import resolve_config_dir
from .definition import generation_source
from .schema import validate_hardware_yaml

STACK_ERRORS = (
    OSError,
    ValueError,
    RuntimeError,
    subprocess.SubprocessError,
    jinja2.TemplateError,
    yaml.YAMLError,
)


@dataclass(frozen=True)
class StackRequest:
    robot_root: Path
    run_dir: Path
    config_dir: Path
    source_text: str


WriteStack = Callable[[StackRequest], None]


def stack_request(
    robot_root: Path, run_dir: Path, config: Path | None = None
) -> StackRequest:
    robot_root = robot_root.resolve()
    config_dir = resolve_config_dir(robot_root.name)
    if config is None:
        source_text = generation_source(config_dir, robot_root, robot_root.name)
    else:
        source_text = config.read_text(encoding="utf-8")
    data = yaml.safe_load(source_text)
    if not isinstance(data, dict):
        raise ValueError("invalid hardware config: the YAML root must be a mapping")
    validate_hardware_yaml(data)
    return StackRequest(robot_root, run_dir, config_dir, source_text)


def run_stack_command(
    description: str, write_stack: WriteStack, argv: Sequence[str] | None = None
) -> int:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("robot_root", type=Path, help="Folder of the robot package.")
    parser.add_argument("run_dir", type=Path, help="Folder the files are written to.")
    parser.add_argument(
        "--config",
        type=Path,
        help="Resolved hardware YAML to render (default: the active configuration).",
    )
    args = parser.parse_args(argv)
    try:
        write_stack(stack_request(args.robot_root, args.run_dir, args.config))
    except STACK_ERRORS as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
