# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

import yaml

CATALOGUE_PATH = Path(__file__).with_name("actuators.yaml")


@cache
def catalogue() -> dict[str, Any]:
    return yaml.safe_load(CATALOGUE_PATH.read_text())


def actuator_spec(ref: str) -> dict[str, Any]:
    actuator_type, _, variant = ref.partition("/")
    family = catalogue().get(actuator_type)
    variants = (family or {}).get("variants", {})
    if variant not in variants:
        raise KeyError(f"unknown actuator model {ref!r}")
    shared = {k: v for k, v in family.items() if k != "variants"}
    return {**shared, **variants[variant]}


def actuator_models_used(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    refs = {a["model"] for a in config.get("actuators", []) if a.get("model")}
    return {ref: actuator_spec(ref) for ref in sorted(refs)}


def actuator_values_by_joint(config: dict[str, Any], key: str) -> dict[str, float]:
    values = {}
    for actuator in config.get("actuators", []):
        ref = actuator.get("model")
        if ref and key in (spec := actuator_spec(ref)):
            values[actuator["urdf_joint"]] = float(spec[key])
    return values
