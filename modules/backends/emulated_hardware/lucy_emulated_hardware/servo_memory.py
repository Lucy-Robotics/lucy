# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_emulated_hardware.feetech_servos import FeetechServos
from lucy_emulated_hardware.feetech_servos import LOCKED_REGISTERS
import numpy as np


class ServoMemory:
    """What the servos still know once unplugged, in a file."""

    def __init__(self, file: Path, servos: FeetechServos) -> None:
        self._file = file
        self._kept = servos.memory[:, LOCKED_REGISTERS.start : LOCKED_REGISTERS.stop]
        if file.is_file():
            stored = np.frombuffer(file.read_bytes(), dtype=np.uint8)
            if stored.size == self._kept.size:
                self._kept[:] = stored.reshape(self._kept.shape)
        self._saved = self._kept.copy()

    def save(self) -> None:
        if (self._kept == self._saved).all():
            return
        written = self._file.with_suffix(".new")
        written.write_bytes(self._kept.tobytes())
        written.replace(self._file)
        self._saved = self._kept.copy()
