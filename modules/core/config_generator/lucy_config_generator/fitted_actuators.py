# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from typing import Any

import yaml

from .actuators import interchangeable_models
from .root_blocks import read_root_block
from .root_blocks import set_root_block

FITTED_ACTUATORS_KEY = "fitted_actuators"


def actuator_rows(config: Any) -> list[dict[str, Any]]:
    rows = config.get("actuators") if isinstance(config, dict) else None
    return [row for row in rows or [] if isinstance(row, dict)]


def models_by_id(text: str) -> dict[str, str]:
    return _models(yaml.safe_load(text))


def fitted_models(config: Any) -> dict[str, str]:
    block = config.get(FITTED_ACTUATORS_KEY) if isinstance(config, dict) else None
    if not isinstance(block, dict):
        return {}
    return {key: model for key, model in block.items() if _is_name(model)}


def with_fitted_actuators_of(previous_text: str, text: str) -> str:
    return with_fitted_actuators(
        text, read_root_block(previous_text, FITTED_ACTUATORS_KEY)
    )


def with_fitted_actuators(text: str, models: dict[str, str]) -> str:
    declared = models_by_id(text)
    kept = {key: model for key, model in models.items() if key in declared}
    return set_root_block(text, FITTED_ACTUATORS_KEY, kept) if kept else text


def validate_fitted_actuators(config: dict[str, Any]) -> None:
    block = config[FITTED_ACTUATORS_KEY]
    if not isinstance(block, dict):
        raise ValueError(f"{FITTED_ACTUATORS_KEY} must map actuator ids to their model")
    declared = _models(config)
    for actuator_id, model in block.items():
        field = f"{FITTED_ACTUATORS_KEY}.{actuator_id}"
        if actuator_id not in declared:
            raise ValueError(f"{field}: no actuator with a model has this id")
        if not _is_name(model):
            raise ValueError(f"{field} must be a model, <type>/<variant>")
        allowed = interchangeable_models(declared[actuator_id])
        if allowed and model not in allowed:
            raise ValueError(f"{field}: {model!r} is not one of {', '.join(allowed)}")


def _is_name(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


def _models(config: Any) -> dict[str, str]:
    return {
        row["id"]: row["model"]
        for row in actuator_rows(config)
        if row.get("id") and row.get("model")
    }
