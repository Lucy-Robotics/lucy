# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import jinja2

from .ros2_control import Controller

_SHARED_TEMPLATES = Path(__file__).resolve().parent / "templates"


def jinja_env(*template_dirs: Path) -> jinja2.Environment:
    return jinja2.Environment(
        loader=jinja2.FileSystemLoader([*template_dirs, _SHARED_TEMPLATES]),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_controllers(
    update_rate: int,
    controllers: Sequence[Controller],
    extra_joints: Sequence[str] = (),
    env: jinja2.Environment | None = None,
) -> str:
    env = env or jinja_env()
    return env.get_template("controllers.yaml.j2").render(
        update_rate=update_rate,
        controllers=controllers,
        extra_joints=extra_joints,
    )
