# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_config_generator.robot_override import overridden_definition
import pytest

BASE = {
    "robot_name": "r",
    "controller_manager": {"update_rate": 100, "other": 1},
    "actuators": [
        {"id": "a", "model": "m/1", "direction": 1},
        {"id": "b", "model": "m/1", "direction": 1},
    ],
}


def actuators(override):
    return overridden_definition(BASE, override)["actuators"]


def test_a_star_changes_every_actuator_and_keeps_the_rest_of_the_row():
    assert actuators({"actuators": {"*": {"model": "m/2"}}}) == [
        {"id": "a", "model": "m/2", "direction": 1},
        {"id": "b", "model": "m/2", "direction": 1},
    ]


def test_an_actuator_id_wins_over_the_star():
    override = {"actuators": {"b": {"model": "m/3"}, "*": {"model": "m/2"}}}
    assert [row["model"] for row in actuators(override)] == ["m/2", "m/3"]


def test_a_nested_value_changes_alone_and_the_base_is_left_as_it_was():
    changed = overridden_definition(BASE, {"controller_manager": {"update_rate": 50}})
    assert changed["controller_manager"] == {"update_rate": 50, "other": 1}
    assert BASE["controller_manager"]["update_rate"] == 100


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"actuators": {"jaww": {}}}, "no jaww"),
        ({"actuator": {}}, "no actuator"),
        ({"actuators": [{"id": "a"}]}, "must map"),
        ({"actuators": {"*": {"modle": "m/2"}}}, r"actuators\.\*: .* no modle"),
        ({"actuators": {"a": "m/2"}}, "actuators.a: must be a mapping"),
        ({"controller_manager": {"rate": 50}}, "controller_manager: .* no rate"),
        ({"controller_manager": 50}, "controller_manager: must be a mapping"),
    ],
)
def test_an_override_that_matches_nothing_is_refused(override, message):
    with pytest.raises(ValueError, match=message):
        overridden_definition(BASE, override)
