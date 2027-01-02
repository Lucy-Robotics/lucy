# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator import actuators
from lucy_config_generator.actuators import require_actuator_drivers
import pytest


def test_real_hardware_needs_the_driver_of_every_actuator_model(tmp_path, monkeypatch):
    monkeypatch.setattr(actuators, "catalogue", lambda: {})
    hardware_yaml = tmp_path / "active.yaml"
    require_actuator_drivers(hardware_yaml)
    hardware_yaml.write_text("actuators:\n  - {id: a}\n")
    require_actuator_drivers(hardware_yaml)
    hardware_yaml.write_text("actuators:\n  - {id: a, model: sts3215/12v_345}\n")
    with pytest.raises(LookupError, match="no installed driver describes sts3215/12v"):
        require_actuator_drivers(hardware_yaml)
