# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_config_generator import actuators
from lucy_config_generator.definition import seeded_text
from lucy_config_store.store import ConfigStore

AT_12V = "sts3215/12v_345"
AT_7V4 = "sts3215/7v4_345"


def test_the_choices_are_the_interchangeable_models_of_the_robot(tmp_path, monkeypatch):
    drivers = tmp_path / actuators.INDEX / "lucy_feetech"
    drivers.parent.mkdir(parents=True)
    drivers.write_text(
        "sts3215: {protocol: feetech, variants: {12v_345: {}, 7v4_345: {}}}",
        encoding="utf-8",
    )
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path))
    monkeypatch.setattr(actuators, "catalogue", actuators.catalogue.__wrapped__)
    store = ConfigStore(tmp_path / "hardware")
    definition = f"actuators:\n  - {{id: jaw, model: {AT_12V}}}\n  - {{id: led}}\n"
    store.write_named_yaml("default", seeded_text("r", definition))
    assert store.actuator_model_choices() == {
        "jaw": {"default": AT_12V, "options": [AT_12V, AT_7V4]}
    }


def test_a_store_without_a_default_preset_has_no_choices(tmp_path):
    assert ConfigStore(tmp_path / "empty").actuator_model_choices() == {}
