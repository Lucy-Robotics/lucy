"""Keeps real hardware gated until the arm is known to fit the active preset."""

from __future__ import annotations

from collections.abc import Callable

from lucy_calibration.store import ConfigStore

from .control_lock import ControlLock
from .firmware_client import FirmwareBackend
from .firmware_client import FirmwareUnreachable
from .identity import Identity
from .session import IDLE
from .sim_backend import SimBackend


class ControlGate:
    def __init__(
        self,
        *,
        real: bool,
        backend: FirmwareBackend | SimBackend,
        lock: ControlLock,
        store: ConfigStore,
        identity_fn: Callable[[], Identity],
    ) -> None:
        self._real = real
        self._backend = backend
        self._lock = lock
        self._store = store
        self._identity_fn = identity_fn

    def restore_selection(self) -> None:
        """Tell a firmware that cannot choose between several adapters which one was chosen."""
        selected = self._store.selected_adapter()
        if not selected:
            return
        try:
            status = self._backend.status()
            plugged = {a.get("serial") for a in status.get("adapters") or []}
            if status.get("link") == "ambiguous" and selected in plugged:
                self._backend.select(selected)
        except FirmwareUnreachable:
            pass

    def update(self, phase: str) -> None:
        if not self._real or phase != IDLE:
            return
        if self._identity_fn().control_allowed:
            self._lock.release()
        else:
            self._lock.acquire()
