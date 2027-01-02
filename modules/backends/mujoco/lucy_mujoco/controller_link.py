# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import logging
import time

from lucy_mujoco.shared_table import LayoutMismatch
from lucy_mujoco.shared_table import SharedTable

log = logging.getLogger(__name__)

# As CONTROLLER_TIMEOUT in modules/backends/hardware/common/host/src/bridge_link.rs.
CONTROLLER_TIMEOUT_S = 1.0


class ControllerLink:
    """
    Follow the controller of a node from one shared memory segment to the next.

    A heartbeat on the leftover of a dead controller would make it look alive, and the
    next controller refuses to replace a live segment. So a segment stays untouched until
    its controller writes, and is left once the controller is silent.
    """

    def __init__(
        self, node: str, actuators: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._node = node
        self._actuators = actuators
        self._clock = clock
        self._table: SharedTable | None = None
        self._last_mismatch = ""
        self._last_seq = 0
        self._last_change = 0.0
        self._controller_writes = False

    def follow(self) -> SharedTable | None:
        """Return the table while its controller writes; to call at each tick."""
        now = self._clock()
        if self._table is None:
            self._table = self._attach()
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

    def _attach(self) -> SharedTable | None:
        try:
            table = SharedTable.attach(self._node, self._actuators)
            if table is not None:
                self._last_mismatch = ""
            return table
        except LayoutMismatch as mismatch:
            if str(mismatch) != self._last_mismatch:
                self._last_mismatch = str(mismatch)
                log.warning("Waiting for shared memory of %s: %s", self._node, mismatch)
            return None

    def close(self) -> None:
        if self._table is not None:
            self._table.close()
        self._table = None
        self._controller_writes = False
