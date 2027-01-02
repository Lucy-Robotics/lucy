# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from functools import cache
import os
from pathlib import Path
from typing import Any

import yaml

INDEX = Path("share", "ament_index", "resource_index", "lucy_actuators")


@cache
def catalogue() -> dict[str, Any]:
    """Every actuator family the installed drivers describe."""
    prefixes = [
        p for p in os.environ.get("AMENT_PREFIX_PATH", "").split(os.pathsep) if p
    ]
    families: dict[str, Any] = {}
    for prefix in reversed(prefixes):
        for path in sorted(Path(prefix, INDEX).glob("*")):
            families |= yaml.safe_load(path.read_text(encoding="utf-8"))
    return families


def actuator_spec(ref: str) -> dict[str, Any]:
    """Empty when no installed driver describes the actuator, as on an emulator-only install."""
    actuator_type, _, variant = ref.partition("/")
    family = catalogue().get(actuator_type)
    if family is None:
        return {}
    variants = family.get("variants", {})
    if variant not in variants:
        raise KeyError(f"unknown actuator model {ref!r}")
    shared = {k: v for k, v in family.items() if k != "variants"}
    return {**shared, **variants[variant]}


def interchangeable_models(ref: str) -> list[str]:
    family = catalogue().get(ref.partition("/")[0])
    if family is None:
        return []
    return [
        f"{actuator_type}/{variant}"
        for actuator_type, other in catalogue().items()
        if other.get("protocol") == family.get("protocol")
        for variant in other.get("variants", {})
    ]


def actuator_models_used(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {ref: spec for ref in _models(config) if (spec := actuator_spec(ref))}


def models_without_driver(config: dict[str, Any]) -> list[str]:
    return [ref for ref in _models(config) if not actuator_spec(ref)]


def require_actuator_drivers(hardware_yaml: Path) -> None:
    """Raise ``LookupError`` when no installed driver gives the limits of an actuator model."""
    if not hardware_yaml.is_file():
        return
    config = yaml.safe_load(hardware_yaml.read_text(encoding="utf-8")) or {}
    if missing := models_without_driver(config):
        raise LookupError(
            f"no installed driver describes {', '.join(missing)}: check the model name "
            "in the robot definition, or run `pixi run build`"
        )


def _models(config: dict[str, Any]) -> list[str]:
    return sorted({a["model"] for a in config.get("actuators", []) if a.get("model")})


def actuator_values_by_joint(config: dict[str, Any], key: str) -> dict[str, float]:
    values = {}
    for actuator in config.get("actuators", []):
        ref = actuator.get("model")
        if ref and key in (spec := actuator_spec(ref)):
            values[actuator["urdf_joint"]] = float(spec[key])
    return values
