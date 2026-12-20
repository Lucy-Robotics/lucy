# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
The shared memory between a ros2_control node and whatever drives its servos.

Same layout and name as ``ActuatorSharedState`` (modules/core/ros2_control) and
``SharedTable`` (modules/backends/hardware/common/core/src/data.rs): keep the three in step.
"""

from __future__ import annotations

from multiprocessing.shared_memory import SharedMemory
import os
import struct

import numpy as np

MAX_ACTUATORS_OFFSET = 136
HEADER = {
    "command_seq": (np.uint64, 0),
    "state_seq": (np.uint64, 64),
    "heartbeat": (np.uint64, 128),
    "max_actuators": (np.uint32, MAX_ACTUATORS_OFFSET),
    "link_state": (np.uint32, 140),
}
PAYLOAD_OFFSET = 144
PAYLOAD = (
    "commands",
    "velocities",
    "accelerations",
    "torque_enabled",
    "positions",
    "temperatures",
    "efforts",
    "currents",
    "loads",
    "voltages",
)


def table_layout(actuators: int) -> np.dtype:
    column = np.dtype((np.float32, actuators))
    fields = dict(HEADER)
    for index, name in enumerate(PAYLOAD):
        fields[name] = (column, PAYLOAD_OFFSET + index * column.itemsize)
    return np.dtype(fields)


def segment_name(node: str) -> str:
    """Name of the segment of ``node`` in this ROS domain, as ``lucy_shm_name`` builds it."""
    domain = os.environ.get("ROS_DOMAIN_ID", "")
    number = int(domain) if domain.isascii() and domain.isdigit() else 0
    return f"{node.lstrip('/')}.domain{number}"


class SharedTable:

    def __init__(self, memory: SharedMemory, actuators: int) -> None:
        self._memory = memory
        self._table = np.ndarray((), table_layout(actuators), memory.buf)

    @classmethod
    def attach(cls, node: str, actuators: int) -> SharedTable | None:
        """Open the table of ``node``, or None until its hardware interface has set it up."""
        try:
            # track=False: the hardware interface owns the segment, Python must not unlink it.
            memory = SharedMemory(name=segment_name(node), track=False)
        except (FileNotFoundError, ValueError):  # ValueError: created, still empty
            return None
        if memory.size >= table_layout(actuators).itemsize:
            (declared,) = struct.unpack_from("=I", memory.buf, MAX_ACTUATORS_OFFSET)
            if declared == actuators:
                return cls(memory, actuators)
        memory.close()
        return None

    def read_command(self) -> tuple[np.ndarray, np.ndarray] | None:
        """Goal angles and torque switches, or None while the writer is halfway through."""
        seq = int(self._table["command_seq"])
        goals = self._table["commands"].copy()
        torque_on = self._table["torque_enabled"] >= 0.5
        if seq % 2 or seq != int(self._table["command_seq"]):
            return None
        return goals, torque_on

    def write_state(
        self, positions: np.ndarray, efforts: np.ndarray, volts: float
    ) -> None:
        """Publish the servo readings, and that the link is up and alive."""
        self._table["state_seq"] += 1
        self._table["positions"] = positions
        self._table["efforts"] = efforts
        self._table["voltages"] = volts
        self._table["state_seq"] += 1
        self._table["link_state"] = 1
        self._table["heartbeat"] += 1

    def close(self) -> None:
        """Report the link down, then detach."""
        self._table["link_state"] = 0
        del (
            self._table
        )  # the memory cannot be closed while an array still points into it
        self._memory.close()
