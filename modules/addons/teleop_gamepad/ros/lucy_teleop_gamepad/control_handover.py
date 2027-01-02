# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations


def should_disable(previous: str | None, new: str) -> bool:
    return previous is not None and new != previous
