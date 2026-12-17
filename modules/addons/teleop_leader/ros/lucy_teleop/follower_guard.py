# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

import json

SETTLE_S = 3.0


def open_follower_serial(status_json: str) -> str:
    try:
        arms = json.loads(status_json).get("arms") or []
    except (ValueError, AttributeError):
        return ""
    return next(
        (
            str(arm.get("serial") or "")
            for arm in arms
            if isinstance(arm, dict) and arm.get("open")
        ),
        "",
    )


class SettledLeader:

    def __init__(self, settle_s: float = SETTLE_S) -> None:
        self._settle_s = settle_s
        self._device: str | None = None
        self._since = 0.0

    def update(self, device: str | None, now: float) -> str | None:
        if device != self._device:
            self._device, self._since = device, now
        if device is None or now - self._since < self._settle_s:
            return None
        return device
