"""Building and writing the calibration preset from the accepted joints."""

from __future__ import annotations

import json

from lucy_calibration.rules import apply_to_text
from lucy_calibration.rules import CalibrationError
from lucy_calibration.rules import homing_offsets_by_actuator
from lucy_calibration.rules import set_calibration_block
from lucy_calibration.rules import validate_calibration
from lucy_config_generator.fitted_actuators import with_fitted_actuators_of
from lucy_config_generator.limits import urdf_limits_from_config
from lucy_config_generator.schema import validate_hardware_yaml
from lucy_config_store.store.yaml_io import atomic_write_text
import yaml

from .constants import APPLIED
from .constants import LEADER
from .constants import MARGIN_RAD
from .constants import PRESET_NAME
from .constants import REVIEW
from .constants import SessionError
from .constants import TEMPLATE_PRESET


class SessionApplyMixin:
    """Turn the accepted joints into a hardware preset, then write it out."""

    def _apply(self, argument: str) -> None:
        self._need_phase(REVIEW)
        calibration = self.lerobot_calibration()
        if self._role == LEADER:
            self._write_limits(calibration, protect=False)
            self._save_leader(calibration)
            return
        self._write_limits(calibration)
        self._write_preset(calibration, argument)

    def _write_limits(self, calibration: dict, protect: bool = True) -> None:
        records = [
            {
                "id": c["id"],
                "homing_offset": c["homing_offset"],
                "min_limit": c["range_min"],
                "max_limit": c["range_max"],
            }
            for c in calibration.values()
        ]
        self._call(
            self._call_firmware(
                self._backend.restore_homing,
                self._serial,
                records,
                message="The host firmware is not answering: try again.",
            )
        )
        self._new = records
        self._journal()
        if protect:
            self._write_protection()

    def _write_protection(self) -> None:
        """Write the current and torque protection the robot's profile sets for its joints."""
        entries = [
            {"id": j["id"], **j["protection"]}
            for j in self._joints
            if j.get("protection")
        ]
        if not entries:
            return
        self._call(
            self._call_firmware(
                self._backend.set_protection,
                self._serial,
                entries,
                message="The host firmware is not answering: try again.",
            )
        )

    def _previous_preset(self, name: str) -> str:
        for previous in (self._store.bound_config(self._serial), name):
            if previous in self._store.list_configs():
                return self._store.read_named_yaml(previous)
        return ""

    def _write_preset(self, calibration: dict, argument: str) -> None:
        name = argument.strip() or f"{self._prefix}_{self._serial}"
        if not PRESET_NAME.fullmatch(name) or name == TEMPLATE_PRESET:
            raise SessionError("bad_preset_name", f"Not a usable preset name: {name}")

        try:
            validate_calibration(calibration)
            text, _limits, _warnings = apply_to_text(
                self._store.read_named_yaml(TEMPLATE_PRESET),
                calibration,
                margin_rad=MARGIN_RAD,
                full_turn_motors=[
                    j["motor"] for j in self._joints if j.get("full_turn")
                ],
            )
            config = yaml.safe_load(text)
            text = set_calibration_block(
                text,
                calibrated_at=self._clock(),
                homing_offsets=homing_offsets_by_actuator(calibration, config),
                adapter_serial=self._serial,
            )
            text = with_fitted_actuators_of(self._previous_preset(name), text)
            config = yaml.safe_load(text)
            validate_hardware_yaml(config)
            urdf_limits_from_config(config)
        except (CalibrationError, KeyError, OSError, ValueError, yaml.YAMLError) as e:
            raise SessionError(
                "apply_failed", f"Could not build the preset: {e}"
            ) from e

        self._store.write_named_yaml(name, text)
        atomic_write_text(
            self._store.lerobot_json_path(name),
            json.dumps(calibration, indent=4) + "\n",
        )
        self._preset = name
        self._phase = APPLIED
        self._journal()
