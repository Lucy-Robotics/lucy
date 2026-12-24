# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import os

from one_joint_robot import HardwareInterface
import pytest


@pytest.fixture
def hardware_interface(monkeypatch):
    # Keeps the segments of two runs on one machine apart.
    monkeypatch.setenv("ROS_DOMAIN_ID", str(os.getpid()))
    interface = HardwareInterface()
    yield interface
    interface.remove()
