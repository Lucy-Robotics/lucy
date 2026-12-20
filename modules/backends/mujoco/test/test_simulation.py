# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.simulation import Simulation
import numpy as np
from one_joint_robot import DEFAULT
from one_joint_robot import DIRECTION
from one_joint_robot import OFFSET
from one_joint_robot import URDF
import pytest


@pytest.fixture
def simulation():
    return Simulation(URDF)


def test_the_robot_starts_at_the_default_angle_of_its_servos(simulation):
    (group,) = simulation.groups
    assert simulation.servo_angles(group) == pytest.approx([DEFAULT])
    assert simulation.data.joint("Shoulder").qpos == pytest.approx(
        (DEFAULT - OFFSET) * DIRECTION
    )


def test_the_link_on_the_fixed_base_does_not_collide_with_it(simulation):
    assert simulation.data.ncon == 0


def test_a_servo_never_pushes_harder_than_its_stall_torque(simulation):
    (group,) = simulation.groups
    simulation.command(group, np.array([OFFSET + 1.0]), np.array([True]))
    simulation.advance_to(0.004)
    assert abs(simulation.servo_torques(group)[0]) == pytest.approx(2.94)
