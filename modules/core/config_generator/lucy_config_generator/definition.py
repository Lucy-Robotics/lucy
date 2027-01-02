# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path

import yaml

from .data_dir import definition_file
from .fitted_actuators import actuator_rows
from .fitted_actuators import fitted_models
from .root_blocks import read_root_block
from .root_blocks import set_root_block

DEFINITION_KEY = "definition"
META_KEY = "meta"


def definition_hash(text: str) -> str:
    data = yaml.safe_load(text)
    for actuator in actuator_rows(data):
        actuator.pop("model", None)
    canonical = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def seeded_text(robot_package: str, text: str) -> str:
    return _stamped(text, robot_package, definition_hash(text))


@lru_cache(maxsize=8)
def with_actuator_models_of(definition_text: str, text: str) -> str:
    try:
        definition, data = yaml.safe_load(definition_text), yaml.safe_load(text)
    except yaml.YAMLError:
        return text
    actuator_models = {
        row.get("id"): row.get("model") for row in actuator_rows(definition)
    } | fitted_models(data)
    changed = False
    for actuator in actuator_rows(data):
        actuator_model = actuator_models.get(actuator.get("id"))
        if actuator_model and actuator.get("model") != actuator_model:
            actuator["model"] = actuator_model
            changed = True
    return yaml.safe_dump(data, sort_keys=False) if changed else text


def _stamped(text: str, robot_package: str, definition_id: str) -> str:
    stamp = {"package": robot_package, "hash": definition_id}
    return set_root_block(text, DEFINITION_KEY, stamp)


def read_definition(package_root: Path) -> str | None:
    path = definition_file(package_root)
    return path.read_text(encoding="utf-8") if path.is_file() else None


def active_source(active_text: str, definition_text: str | None) -> str | None:
    if definition_text is None:
        return active_text
    stamped = read_root_block(active_text, DEFINITION_KEY).get("hash")
    if stamped != definition_hash(definition_text):
        return None
    return with_actuator_models_of(definition_text, active_text)


def generation_source(config_dir: Path, package_root: Path, robot_package: str) -> str:
    active = config_dir / "active.yaml"
    definition = read_definition(package_root)
    if active.is_file():
        source = active_source(active.read_text(encoding="utf-8"), definition)
        if source is not None:
            return source
    if definition is not None:
        return seeded_text(robot_package, definition)
    raise FileNotFoundError(
        f"no {active} and no robot definition to seed it "
        f"from ({definition_file(package_root)} is missing; rebuild {robot_package}?)"
    )
