"""Read the calibration stored in the arm, and keep it while a later reading fails."""

from __future__ import annotations

from .firmware_client import FirmwareUnreachable


class HomingReader:
    """The last homing read from the connected arm."""

    def __init__(self) -> None:
        self._serial = None
        self._homing: list[dict] | None = None

    def forget(self) -> None:
        self._homing = None

    def read(self, backend, status: dict | None) -> list[dict] | None:
        if status is None:
            return None
        serial = status.get("open_serial") if status.get("link") == "open" else None
        if serial != self._serial:
            self.forget()
        self._serial = serial
        if serial is None:
            return None
        try:
            reply = backend.read_homing()
        except FirmwareUnreachable:
            return self._homing
        if reply.get("ok"):
            self._homing = reply.get("homing")
        return self._homing
