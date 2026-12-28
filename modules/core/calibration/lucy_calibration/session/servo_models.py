"""Which servo models the preset being built gets."""

from __future__ import annotations

import json

from lucy_calibration.rules import actuator_ids_by_servo
from lucy_config_generator.fitted_actuators import FITTED_ACTUATORS_KEY
from lucy_config_generator.root_blocks import read_root_block
import yaml

from .constants import LEADER
from .constants import REVIEW
from .constants import SessionError
from .constants import TEMPLATE_PRESET


class SessionServoModelsMixin:

    def _enter_review(self) -> None:
        self._phase = REVIEW
        if self._role != LEADER:
            self._load_servo_models()

    def _load_servo_models(self) -> None:
        try:
            template = yaml.safe_load(self._store.read_named_yaml(TEMPLATE_PRESET))
            self._actuator_ids = actuator_ids_by_servo(template)
            self._model_choices = self._store.actuator_model_choices()
            if self._servo_models is None:
                self._servo_models = self._known_servo_models()
        except (KeyError, OSError, ValueError, yaml.YAMLError) as e:
            raise SessionError(
                "models_unreadable", f"Could not read the servo models: {e}"
            ) from e

    def _forget_servo_models(self) -> None:
        self._servo_models = None
        self._model_choices = {}
        self._actuator_ids = {}

    def _fit_actuators(self, argument: str) -> None:
        self._need_phase(REVIEW)
        self._servo_models = {**(self._servo_models or {}), **self._chosen(argument)}
        self._journal()

    def _chosen(self, argument: str) -> dict[str, str]:
        try:
            models = json.loads(argument)
        except ValueError:
            models = None
        if not isinstance(models, dict):
            raise SessionError("bad_models", "Expected a model for each actuator id.")
        for actuator_id, model in models.items():
            choice = self._model_choices.get(actuator_id)
            if choice is None:
                raise SessionError(
                    "unknown_actuator", f"{actuator_id} has no servo model to choose."
                )
            if model not in choice["options"]:
                raise SessionError(
                    "unknown_model", f"{actuator_id} cannot have the model {model}."
                )
        return models

    def _servo_model_status(self, servo_id: int) -> dict[str, str]:
        actuator_id = self._actuator_ids.get(servo_id, "")
        default = self._model_choices.get(actuator_id, {}).get("default", "")
        model = (self._servo_models or {}).get(actuator_id, default)
        return {"actuator": actuator_id, "model": model}

    def _changed_servo_models(self) -> dict[str, str]:
        return {
            actuator_id: model
            for actuator_id, model in (self._servo_models or {}).items()
            if model != self._model_choices.get(actuator_id, {}).get("default")
        }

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
