# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_config_generator.definition import seeded_text
from lucy_config_generator.fitted_actuators import models_by_id
from lucy_config_store.store import ConfigStore
import pytest

AT_12V = "sts3215/12v_345"
AT_7V4 = "sts3215/7v4_345"
DEFINITION = f"actuators:\n  - {{id: jaw, model: {AT_12V}}}\n"
FITTED = seeded_text("r", DEFINITION) + f"fitted_actuators: {{jaw: {AT_7V4}}}\n"


@pytest.fixture
def store(tmp_path):
    store = ConfigStore(tmp_path / "hardware")
    store.write_named_yaml("default", seeded_text("r", DEFINITION))
    store.write_named_yaml("arm_12v", seeded_text("r", DEFINITION))
    store.write_named_yaml("arm_7v4", FITTED)
    return store


def test_activating_the_preset_of_another_arm_changes_the_models(store):
    for name, model in [("arm_7v4", AT_7V4), ("arm_12v", AT_12V), ("arm_7v4", AT_7V4)]:
        store.activate(name)
        assert models_by_id(store.read_active_yaml()) == {"jaw": model}
        assert models_by_id(store.read_named_yaml(name)) == {"jaw": model}


def test_a_copy_of_a_preset_keeps_its_models(store):
    store.write_named_yaml("copy", store.read_named_yaml("arm_7v4"))
    assert models_by_id(store.read_named_yaml("copy")) == {"jaw": AT_7V4}


def test_the_default_preset_cannot_change_the_models_of_the_others(store):
    with pytest.raises(ValueError, match="another name"):
        store.write_named_yaml("default", FITTED)
    assert models_by_id(store.read_named_yaml("arm_12v")) == {"jaw": AT_12V}
