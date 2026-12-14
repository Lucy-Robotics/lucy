"""Commands that only make sense before a calibration session has started."""

from __future__ import annotations

from .constants import IDLE
from .constants import SessionError
from .constants import TEMPLATE_PRESET
from ..identity import valid_serial
from ..rules import TICKS_PER_TURN


class SessionIdleCommandsMixin:
    """Bind an already-calibrated preset to this arm, or pick its USB adapter."""

    def _adopt(self, _argument: str) -> None:
        """Vouch that the active preset fits this arm, calibrated some other way."""
        self._need_phase(IDLE)
        serial = (self._firmware or {}).get("open_serial")
        if not valid_serial(serial):
            raise SessionError(
                "bad_serial", "This USB adapter has no usable serial number."
            )
        name = self._store.get_active_name()
        if name == TEMPLATE_PRESET:
            raise SessionError(
                "not_calibrated", "The stock preset is not calibrated for any arm."
            )
        self._store.bind_adapter(serial, name)
        self._message = f"{name} is now this arm's preset."

    def _from_arm(self, argument: str) -> None:
        self._need_phase(IDLE)
        serial = (self._firmware or {}).get("open_serial")
        if not valid_serial(serial):
            raise SessionError(
                "bad_serial", "This USB adapter has no usable serial number."
            )
        reply = self._call(self._call_firmware(self._backend.read_homing))
        stored = {r["id"]: r for r in reply.get("homing") or []}
        calibration = {}
        for joint in self._joints:
            record = stored.get(joint["id"])
            if record is None:
                raise SessionError("servos", f"{joint['name']} did not answer.")
            span = record["max_limit"] - record["min_limit"]
            partial = span < joint["min_span"] or span >= TICKS_PER_TURN - 1
            if not joint.get("full_turn") and partial:
                low, high = record["min_limit"], record["max_limit"]
                why = (
                    "the factory limits, no calibration"
                    if span >= TICKS_PER_TURN - 1
                    else f"a range of {span} ticks, short of a full sweep ({joint['min_span']})"
                )
                raise SessionError(
                    "no_stored_calibration",
                    f"{joint['name']} stores limits {low}-{high}: {why}. Calibrate the arm.",
                )
            calibration[joint["motor"]] = {
                "id": joint["id"],
                "drive_mode": 0,
                "homing_offset": record["homing_offset"],
                "range_min": record["min_limit"],
                "range_max": record["max_limit"],
            }
        if not any(c["homing_offset"] for c in calibration.values()):
            raise SessionError(
                "no_stored_calibration", "The arm holds no calibration: calibrate it."
            )
        self._serial = serial
        try:
            self._write_preset(calibration, argument)
        finally:
            self._serial = ""
        self._store.clear_journal()
        self._phase = IDLE
        self._message = "Calibration read from the arm."

    def _select_adapter(self, serial: str) -> None:
        self._need_phase(IDLE)
        if not valid_serial(serial):
            raise SessionError("bad_serial", "Not a usable adapter serial.")
        self._call(self._call_firmware(self._backend.select, serial))
        self._store.select_adapter(serial)
