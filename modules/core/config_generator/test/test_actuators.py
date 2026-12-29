"""Actuator catalogue: a variant inherits its type's specs, actuators reference it."""

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.actuators import actuator_models_used
from lucy_config_generator.actuators import actuator_spec
from lucy_config_generator.actuators import actuator_values_by_joint
from lucy_config_generator.actuators import models_without_driver
from lucy_config_generator.schema import validate_hardware_yaml
import pytest
import yaml

_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "test_mapping.yaml"
_DRIVER = """
sts3215:
  ticks_per_turn: 4096
  variants:
    12v_345: {min_volts: 6.0, gear_ratio: 345}
"""


@pytest.fixture(autouse=True)
def installed_driver(install_actuators):
    install_actuators("lucy_feetech", _DRIVER)


def _with_actuator_models(*refs):
    data = yaml.safe_load(_FIXTURE.read_text(encoding="utf-8"))
    for actuator, ref in zip(data["actuators"], refs):
        actuator["model"] = ref
    return data


def test_variant_inherits_type_specs_and_adds_its_own():
    spec = actuator_spec("sts3215/12v_345")
    assert spec["ticks_per_turn"] == 4096
    assert spec["min_volts"] == 6.0
    assert spec["gear_ratio"] == 345
    assert "variants" not in spec


def test_unknown_variant_of_an_installed_driver_is_rejected():
    with pytest.raises(KeyError):
        actuator_spec("sts3215/24v_1")
    with pytest.raises(KeyError):
        actuator_spec("sts3215")


def test_every_installed_driver_adds_its_actuators(install_actuators):
    install_actuators("lucy_other", "ax12: {variants: {12v: {min_volts: 9.0}}}")
    assert actuator_spec("ax12/12v") == {"min_volts": 9.0}
    assert actuator_spec("sts3215/12v_345")["min_volts"] == 6.0


def test_an_actuator_without_its_driver_has_no_specs_but_stays_valid():
    data = _with_actuator_models("ax12/12v", "sts3215/12v_345")
    validate_hardware_yaml(data)
    assert list(actuator_models_used(data)) == ["sts3215/12v_345"]
    assert list(actuator_values_by_joint(data, "min_volts").values()) == [6.0]
    assert models_without_driver(data) == ["ax12/12v"]


def test_schema_accepts_known_model_and_rejects_unknown():
    validate_hardware_yaml(_with_actuator_models("sts3215/12v_345"))
    with pytest.raises(ValueError, match="unknown actuator model 'sts3215/9v'"):
        validate_hardware_yaml(_with_actuator_models("sts3215/9v"))


def test_actuator_models_used_lists_each_one_once():
    data = _with_actuator_models("sts3215/12v_345", "sts3215/12v_345")
    assert list(actuator_models_used(data)) == ["sts3215/12v_345"]


def test_actuator_values_by_joint_skips_actuators_without_model():
    data = _with_actuator_models("sts3215/12v_345")
    first, second = data["actuators"][0], data["actuators"][1]
    values = actuator_values_by_joint(data, "min_volts")
    assert values == {first["urdf_joint"]: 6.0}
    assert second["urdf_joint"] not in values
