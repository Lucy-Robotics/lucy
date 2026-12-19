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

GATE_POLLS = 50  # Polls between deciding whether this arm may be driven (0.2 Hz).
BLOCKED_GATE_POLLS = (
    10  # 1 Hz while it may not, so a replugged arm is seen within a second.
)


def gate_due(polls: int, control_allowed: bool) -> bool:
    return polls % (GATE_POLLS if control_allowed else BLOCKED_GATE_POLLS) == 1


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

    def restore_selection(self, phase: str = IDLE) -> None:
        """Tell a firmware with several adapters the chosen one, else the only calibrated one."""
        selected = self._store.selected_adapter()
        leader = self._store.leader_adapter()
        bound = [s for s in self._store.bound_adapters() if s != leader]
        if not selected and not bound:
            return
        try:
            status = self._backend.status()
            plugged = {a.get("serial") for a in status.get("adapters") or []}
            if status.get("link") == "selected_missing" and phase == IDLE:
                others = [serial for serial in plugged if serial and serial != leader]
                if len(others) == 1:
                    self._backend.select(others[0])
                return
            if status.get("link") != "ambiguous":
                return
            if selected not in plugged:
                bound_plugged = [serial for serial in bound if serial in plugged]
                if len(bound_plugged) != 1:
                    return
                selected = bound_plugged[0]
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
