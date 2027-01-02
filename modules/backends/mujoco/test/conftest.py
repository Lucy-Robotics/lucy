# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco import scene
from one_joint_robot import ACTUATOR_MODEL
from one_joint_robot import HardwareInterface
from one_joint_robot import URDF
import pytest


@pytest.fixture
def hardware_interface(monkeypatch, tmp_path):
    monkeypatch.setenv("LUCY_SHM_DIR", str(tmp_path))
    interface = HardwareInterface()
    yield interface
    interface.remove()


@pytest.fixture
def declare_actuator_model(monkeypatch):
    def declare(**figures) -> str:
        monkeypatch.setattr(
            scene, "actuator_spec", {ACTUATOR_MODEL: figures}.__getitem__
        )
        return URDF.replace(
            '<param name="offset">',
            f'<param name="actuator_model">{ACTUATOR_MODEL}</param><param name="offset">',
        )

    return declare
