# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import mmap
from multiprocessing.shared_memory import SharedMemory
import os
from pathlib import Path
import struct

import numpy as np

# Same layout and name as ActuatorSharedState (drivers/control_chain) and SharedTable
# (common/core/src/data.rs) in modules/backends/hardware: keep the three in step.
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


def windows_name(node: str, shm_dir: str) -> str:
    fnv_1a = 0xCBF29CE484222325
    for byte in shm_dir.rstrip("/\\").encode():
        fnv_1a = (fnv_1a ^ byte) * 0x100000001B3 % 2**64
    return f"{node.lstrip('/')}.dir{fnv_1a:016x}"


def open_segment(node: str) -> tuple[mmap.mmap | SharedMemory, memoryview]:
    shm_dir = os.environ["LUCY_SHM_DIR"]
    if os.name == "nt":
        shared = SharedMemory(name=windows_name(node, shm_dir))
        return shared, shared.buf
    with open(Path(shm_dir, f"{node.lstrip('/')}.shm"), "r+b") as file:
        mapped = mmap.mmap(file.fileno(), 0)
    return mapped, memoryview(mapped)


class SharedTable:

    def __init__(
        self, segment: mmap.mmap | SharedMemory, view: memoryview, actuators: int
    ) -> None:
        self._segment = segment
        self._view = view
        self._table = np.ndarray((), table_layout(actuators), view)

    @classmethod
    def attach(cls, node: str, actuators: int) -> SharedTable | None:
        try:
            segment, view = open_segment(node)
        except (FileNotFoundError, ValueError):  # ValueError: created, still empty
            return None
        if len(view) >= table_layout(actuators).itemsize:
            (declared,) = struct.unpack_from("=I", view, MAX_ACTUATORS_OFFSET)
            if declared == actuators:
                return cls(segment, view, actuators)
        view.release()
        segment.close()
        return None

    @property
    def command_seq(self) -> int:
        """Return the counter each cycle of the controller moves, odd while it writes."""
        return int(self._table["command_seq"])

    @property
    def heartbeat(self) -> int:
        return int(self._table["heartbeat"])

    def read_command(self) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        seq = self.command_seq
        goals = self._table["commands"].copy()
        torque_on = self._table["torque_enabled"] >= 0.5
        speeds = self._table["velocities"].copy()
        if seq % 2 or seq != self.command_seq:
            return None
        return goals, torque_on, speeds

    def write_state(
        self,
        *,
        positions: np.ndarray,
        efforts: np.ndarray,
        currents: np.ndarray,
        loads: np.ndarray,
        volts: float,
    ) -> None:
        self._table["state_seq"] += 1
        self._table["positions"] = positions
        self._table["efforts"] = efforts
        self._table["currents"] = currents
        self._table["loads"] = loads
        self._table["temperatures"] = np.nan  # MuJoCo simulates none.
        self._table["voltages"] = volts
        self._table["state_seq"] += 1
        self._table["link_state"] = 1
        self._table["heartbeat"] += 1

    def close(self) -> None:
        self._table["link_state"] = 0
        self.detach()

    def detach(self) -> None:
        # The segment cannot close while something still points into it.
        del self._table
        self._view.release()
        self._segment.close()
