# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from one_joint_robot import HardwareInterface
import pytest


@pytest.fixture
def hardware_interface(monkeypatch, tmp_path):
    monkeypatch.setenv("LUCY_SHM_DIR", str(tmp_path))
    interface = HardwareInterface()
    yield interface
    interface.remove()
