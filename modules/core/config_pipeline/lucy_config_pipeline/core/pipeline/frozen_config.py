# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable

from lucy_config_generator.effective_config import content_digest
from lucy_config_generator.effective_config import EffectiveConfig

from .request import PipelineAbort
from ..error_format import format_error_lines


def require_unchanged(
    frozen: EffectiveConfig,
    read_active: Callable[[], EffectiveConfig],
    boards_flashed: list[str],
) -> None:
    reason = ""
    try:
        active = read_active()
        if (active.name, content_digest(active.text)) == (
            frozen.name,
            content_digest(frozen.text),
        ):
            return
    except Exception as exc:
        reason = f" ({exc})"
    message = (
        f"the active configuration changed during the run{reason}: the state of the "
        "robot is not confirmed, run the pipeline again"
    )
    if boards_flashed:
        message += f", boards already flashed: {', '.join(boards_flashed)}"
    raise PipelineAbort(message, format_error_lines([message]))
