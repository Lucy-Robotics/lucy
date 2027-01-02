# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_config_generator.definition import with_actuator_models_of
from lucy_config_generator.fitted_actuators import models_by_id
from lucy_config_generator.fitted_actuators import validate_fitted_actuators
from lucy_config_generator.fitted_actuators import with_fitted_actuators_of
import pytest
import yaml

DRIVERS = """
sts3215: {protocol: feetech, variants: {12v_345: {}, 7v4_345: {}}}
ax12: {protocol: dynamixel, variants: {12v: {}}}
"""
DEFINITION = """\
actuators:
  - {id: pitch, model: sts3215/12v_345}
  - {id: jaw, model: sts3215/12v_345}
  - {id: led}
"""
AT_12V = "sts3215/12v_345"
AT_7V4 = "sts3215/7v4_345"
FITTED = f"fitted_actuators: {{jaw: {AT_7V4}}}\n"


@pytest.fixture(autouse=True)
def installed_drivers(install_actuators):
    install_actuators("lucy_drivers", DRIVERS)


@pytest.mark.parametrize("definition", [DEFINITION, ""])
def test_the_model_fitted_in_the_preset_wins_over_the_robot_one(definition):
    resolved = with_actuator_models_of(definition, DEFINITION + FITTED)
    assert models_by_id(resolved) == {"pitch": AT_12V, "jaw": AT_7V4}


def test_a_model_left_in_a_row_is_not_a_choice():
    saved = DEFINITION.replace(AT_12V, AT_7V4)
    assert models_by_id(with_actuator_models_of(DEFINITION, saved)) == {
        "pitch": AT_12V,
        "jaw": AT_12V,
    }


@pytest.mark.parametrize("block", ["7", "[jaw]", "{jaw: 7}", "{jaw: }"])
def test_a_malformed_block_does_not_stop_the_reading(block):
    text = f"{DEFINITION}fitted_actuators: {block}\n"
    assert models_by_id(with_actuator_models_of(DEFINITION, text))["jaw"] == AT_12V


@pytest.mark.parametrize(
    ("block", "reason"),
    [
        (f"{{jaws: {AT_7V4}}}", "fitted_actuators.jaws"),
        (f"{{led: {AT_7V4}}}", "fitted_actuators.led"),
        ("{jaw: sts3215/7v}", "sts3215/7v"),
        ("{jaw: ax12/12v}", "ax12/12v"),
        ("{jaw: 7}", "fitted_actuators.jaw"),
        ("[jaw]", "fitted_actuators"),
        ("", "fitted_actuators"),
    ],
)
def test_a_wrong_choice_is_refused_and_named(block, reason):
    config = yaml.safe_load(f"{DEFINITION}fitted_actuators: {block}\n")
    with pytest.raises(ValueError, match=reason):
        validate_fitted_actuators(config)


def test_a_choice_is_accepted_without_the_driver(install_actuators):
    install_actuators("lucy_drivers", "{}")
    validate_fitted_actuators(yaml.safe_load(DEFINITION + FITTED))


def test_a_rebuilt_preset_keeps_the_choices_of_the_actuators_it_still_has():
    previous = f"fitted_actuators:\n  jaw: {AT_7V4}\n  gone: {AT_7V4}\n"
    rebuilt = yaml.safe_load(with_fitted_actuators_of(previous, DEFINITION))
    assert rebuilt["fitted_actuators"] == {"jaw": AT_7V4}
    assert with_fitted_actuators_of("", DEFINITION) == DEFINITION
