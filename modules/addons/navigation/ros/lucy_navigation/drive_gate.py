# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_teleop_gamepad.control_handover import should_disable


class DriveGate:
    def __init__(self, timeout: float) -> None:
        self.enabled = False
        self._timeout = timeout
        self._last_command: float | None = None
        self._active_client: str | None = None

    def set_enabled(self, enabled: bool) -> bool:
        must_stop = self.enabled and not enabled
        self.enabled = enabled
        self._last_command = None
        return must_stop

    def on_active_client(self, client: str) -> bool:
        previous, self._active_client = self._active_client, client
        return (
            self.enabled
            and should_disable(previous, client)
            and self.set_enabled(False)
        )

    def accept_command(self, now: float) -> bool:
        if self.enabled:
            self._last_command = now
        return self.enabled

    def timed_out(self, now: float) -> bool:
        if self._last_command is None or now - self._last_command <= self._timeout:
            return False
        self._last_command = None
        return True
