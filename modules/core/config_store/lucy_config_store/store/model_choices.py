# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_config_generator.actuators import interchangeable_models
from lucy_config_generator.fitted_actuators import models_by_id
from lucy_config_store.seeding import DEFAULT_PRESET


class ConfigStoreModelChoicesMixin:
    def actuator_model_choices(self) -> dict[str, dict]:
        default = self._named_path(DEFAULT_PRESET)
        if not default.is_file():
            return {}
        declared = models_by_id(default.read_text(encoding="utf-8"))
        return {
            actuator_id: {
                "default": model,
                "options": interchangeable_models(model) or [model],
            }
            for actuator_id, model in declared.items()
        }
