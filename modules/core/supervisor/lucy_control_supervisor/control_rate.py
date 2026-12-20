# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only
"""How often the controllers and the host firmware turn: spare the processor, or be fast."""

from __future__ import annotations

import os

from std_srvs.srv import SetBool
from std_srvs.srv import Trigger

NORMAL_RATE_HZ = 60
RATE_ENV = "LUCY_CONTROL_RATE_HZ"


def control_rate(fast: bool) -> int | None:
    """Return the cycles per second, or None for the rate of the robot's configuration."""
    # Only the host firmware can turn at the rate it is given.
    host = os.environ.get("LUCY_BRIDGE", "").strip() == "host"
    return NORMAL_RATE_HZ if host and not fast else None


class FastService:

    def _on_fast(
        self, request: SetBool.Request, response: SetBool.Response
    ) -> SetBool.Response:
        if self._torque_enabled:
            response.success = False
            response.message = "turn Control Robot off first"
            return response
        before, self._fast = self._fast, request.data
        if before == request.data:
            response.success = True
            return response
        done = self._on_restart(Trigger.Request(), Trigger.Response())
        if not done.success:
            self._fast = before
        response.success, response.message = done.success, done.message
        return response
