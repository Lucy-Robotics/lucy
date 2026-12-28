"""Recalibrating an arm keeps the servos chosen for it."""

from __future__ import annotations

import pytest
from session_support import apply_all
from sim_backend import SIM_SERIAL
import yaml

AT_12V = "sts3215/12v_345"
AT_7V4 = "sts3215/7v4_345"


@pytest.fixture
def fitted_preset(store):
    template = yaml.safe_load(store.read_named_yaml("default"))
    for actuator in template["actuators"]:
        actuator["model"] = AT_12V
    store.write_named_yaml("default", yaml.safe_dump(template, sort_keys=False))

    def write(name: str) -> None:
        preset = {**template, "fitted_actuators": {"jaw": AT_7V4}}
        store.write_named_yaml(name, yaml.safe_dump(preset, sort_keys=False))

    return write


def calibrated_jaw(session, arm, store) -> str:
    apply_all(session, arm)
    preset = yaml.safe_load(store.read_named_yaml(session.status()["preset"]))
    return next(a["model"] for a in preset["actuators"] if a["id"] == "jaw")


def test_the_preset_bound_to_the_arm_gives_its_servos(
    session, arm, store, fitted_preset
):
    fitted_preset("my_arm")
    store.bind_adapter(SIM_SERIAL, "my_arm")
    assert calibrated_jaw(session, arm, store) == AT_7V4


def test_a_preset_calibrated_again_under_its_name_keeps_its_servos(
    session, arm, store, fitted_preset
):
    fitted_preset(f"so101_{SIM_SERIAL}")
    assert calibrated_jaw(session, arm, store) == AT_7V4


def test_the_servos_of_another_arm_are_not_taken(session, arm, store, fitted_preset):
    fitted_preset("other_arm")
    store.bind_adapter("OTHER", "other_arm")
    store.bind_adapter(SIM_SERIAL, "deleted")
    store.activate("other_arm")
    assert calibrated_jaw(session, arm, store) == AT_12V
