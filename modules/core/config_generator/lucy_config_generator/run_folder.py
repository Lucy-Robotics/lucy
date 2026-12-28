# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import shutil
import tempfile
from typing import Iterator

import yaml

from .atomic_write import replace_file
from .control_files import CONTROLLERS_YAML
from .publish import PublishedFiles
from .publish import require_unchanged
from .publish import SOURCE_FILE
from .robot_urdf import write_robot_urdf
from .stack_command import StackRequest

ROBOT_URDF = "robot.urdf"
RSP_YAML = "rsp.yaml"


def write_rsp_params(folder: Path, *, use_sim_time: bool) -> None:
    """Write the parameters ``core.rsp@`` starts robot_state_publisher with."""
    params = {
        "robot_state_publisher": {"ros__parameters": {"use_sim_time": use_sim_time}}
    }
    (folder / RSP_YAML).write_text(yaml.safe_dump(params), encoding="utf-8")


@contextmanager
def staged_run_folder(
    request: StackRequest, generated: PublishedFiles, *, use_sim_time: bool
) -> Iterator[Path]:
    run_dir = request.run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=run_dir, prefix=".stack.") as tmp:
        staging = Path(tmp)
        shutil.copyfile(generated.folder / CONTROLLERS_YAML, staging / CONTROLLERS_YAML)
        write_rsp_params(staging, use_sim_time=use_sim_time)
        (staging / SOURCE_FILE).write_text(request.source_text, encoding="utf-8")
        yield staging
        require_unchanged(generated)
        for path in sorted(staging.iterdir()):
            replace_file(path, run_dir / path.name)


def write_control_stack(
    request: StackRequest, generated: PublishedFiles, ros2_control_xacro: str
) -> None:
    with staged_run_folder(request, generated, use_sim_time=False) as staging:
        write_robot_urdf(
            request.robot_root, generated, ros2_control_xacro, staging / ROBOT_URDF
        )
