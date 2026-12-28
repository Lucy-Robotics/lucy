"""Commands that only make sense before a calibration session has started."""

from __future__ import annotations

from .constants import IDLE
from .constants import SessionError
from .constants import TEMPLATE_PRESET
from ..identity import stored_calibration_problem
from ..identity import valid_serial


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
        self._need_the_models_of(name)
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
            problem = stored_calibration_problem(joint, record)
            if problem:
                raise SessionError(
                    "no_stored_calibration", f"{problem}. Calibrate the arm."
                )
            calibration[joint["motor"]] = {
                "id": joint["id"],
                "drive_mode": 0,
                "homing_offset": record["homing_offset"],
                "range_min": record["min_limit"],
                "range_max": record["max_limit"],
            }
        self._serial = serial
        try:
            self._load_servo_models(serial)
            self._write_preset(calibration, argument)
        finally:
            self._serial = ""
        self._forget_servo_models()
        self._store.clear_journal()
        self._phase = IDLE
        self._message = "Calibration read from the arm."

    def _select_adapter(self, serial: str) -> None:
        self._need_phase(IDLE)
        if not valid_serial(serial):
            raise SessionError("bad_serial", "Not a usable adapter serial.")
        self._call(self._call_firmware(self._backend.select, serial))
        self._store.select_adapter(serial)
