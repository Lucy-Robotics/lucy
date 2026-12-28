"""Which servo models the preset being built gets."""

from __future__ import annotations

from lucy_config_generator.fitted_actuators import FITTED_ACTUATORS_KEY
from lucy_config_generator.root_blocks import read_root_block

from .constants import TEMPLATE_PRESET


class SessionServoModelsMixin:

    def _known_servo_models(self) -> dict[str, str]:
        for name in (
            self._active_preset_of_this_arm(),
            self._store.bound_config(self._serial),
            self._default_preset_name(),
        ):
            if name in self._store.list_configs():
                text = self._store.read_named_yaml(name)
                return read_root_block(text, FITTED_ACTUATORS_KEY)
        return {}

    def _active_preset_of_this_arm(self) -> str:
        name = self._store.get_active_name()
        if name == TEMPLATE_PRESET or self._is_of_another_arm(name):
            return ""
        return name

    def _is_of_another_arm(self, name: str) -> bool:
        if self._store.bound_config(self._serial) == name:
            return False
        calibrated_on = self._store.read_calibration_block(name).get("adapter_serial")
        return calibrated_on not in (None, "", self._serial) or any(
            self._store.bound_config(serial) == name
            for serial in self._store.bound_adapters()
        )
