# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import mmap
from multiprocessing.shared_memory import SharedMemory
import os
from pathlib import Path

from lucy_mujoco import shm_layout
import numpy as np


class LayoutMismatch(Exception):
    pass


def table_layout(actuators: int) -> np.dtype:
    column = np.dtype((shm_layout.ELEMENT, actuators))
    fields = dict(shm_layout.HEADER)
    for index, name in enumerate(shm_layout.COLUMNS):
        fields[name] = (column, shm_layout.PAYLOAD_OFFSET + index * column.itemsize)
    return np.dtype(fields)


def header_field(view: memoryview, name: str) -> int:
    dtype, offset = shm_layout.HEADER[name]
    return int(np.frombuffer(view, dtype, count=1, offset=offset)[0])


def check_version(view: memoryview) -> None:
    found = header_field(view, "layout_version")
    if found == 0:
        raise LayoutMismatch(
            "no layout version yet: the controller is starting, or"
            " lucy_ros2_control_hardware is older than this bridge and must be rebuilt"
        )
    if found != shm_layout.LAYOUT_VERSION:
        raise LayoutMismatch(
            f"layout {found:#010x}, this bridge expects {shm_layout.LAYOUT_VERSION:#010x}:"
            " rebuild lucy_ros2_control_hardware and the bridge together"
        )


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
        table = None
        try:
            if len(view) >= table_layout(actuators).itemsize:
                check_version(view)
                if header_field(view, "max_actuators") == actuators:
                    table = cls(segment, view, actuators)
            return table
        finally:
            if table is None:
                view.release()
                segment.close()

    @property
    def command_seq(self) -> int:
        """Return the counter each cycle of the controller moves, odd while it writes."""
        return int(self._table["command_seq"])

    @property
    def heartbeat(self) -> int:
        return int(self._table["heartbeat"])

    def read_command(self) -> tuple[np.ndarray, np.ndarray] | None:
        seq = self.command_seq
        goals = self._table["commands"].copy()
        torque_on = self._table["torque_enabled"] >= 0.5
        if seq % 2 or seq != self.command_seq:
            return None
        return goals, torque_on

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
