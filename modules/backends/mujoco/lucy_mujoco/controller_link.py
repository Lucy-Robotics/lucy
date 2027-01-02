# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import time

from lucy_mujoco.shared_table import SharedTable

CONTROLLER_TIMEOUT_S = 1.0


class ControllerLink:
    def __init__(
        self, node: str, actuators: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._node = node
        self._actuators = actuators
        self._clock = clock
        self._table: SharedTable | None = None
        self._last_seq = 0
        self._last_change = 0.0
        self._controller_writes = False

    def follow(self) -> SharedTable | None:
        now = self._clock()
        if self._table is None:
            self._table = SharedTable.attach(self._node, self._actuators)
            if self._table is not None:
                self._last_seq = self._table.command_seq
                self._last_change = now
            return None
        seq = self._table.command_seq
        if seq != self._last_seq:
            self._last_seq = seq
            self._last_change = now
            self._controller_writes = True
        elif now - self._last_change >= CONTROLLER_TIMEOUT_S:
            self.close()
        return self._table if self._controller_writes else None

    def close(self) -> None:
        if self._table is not None:
            self._table.close()
        self._table = None
        self._controller_writes = False
