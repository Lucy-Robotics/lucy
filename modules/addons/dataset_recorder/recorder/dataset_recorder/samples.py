# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""What a source sent, looked up by the time it arrived."""

from __future__ import annotations

from collections import deque
import math
from threading import Lock
import time
from typing import Any
from typing import NamedTuple

from dataset_recorder.errors import RecorderError

KEPT_S = 10.0


class Sample(NamedTuple):
    arrived: float
    value: Any


class Samples:
    """The last seconds of one source, written by its receiving thread."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._lock = Lock()
        self._samples: deque[Sample] = deque()

    def add(self, value: Any, arrived: float | None = None) -> None:
        arrived = time.monotonic() if arrived is None else arrived
        with self._lock:
            self._samples.append(Sample(arrived, value))
            while len(self._samples) > 1 and self._samples[1].arrived < (
                arrived - KEPT_S
            ):
                self._samples.popleft()

    def clear(self) -> None:
        with self._lock:
            self._samples.clear()

    def empty(self) -> bool:
        return not self._samples

    def at(self, moment: float, max_age_s: float = math.inf) -> Any:
        """The newest value that had arrived at that moment."""
        with self._lock:
            known = next(
                (s for s in reversed(self._samples) if s.arrived <= moment), None
            )
        if known is None or moment - known.arrived > max_age_s:
            raise RecorderError(f"{self.source} stopped arriving")
        return known.value
