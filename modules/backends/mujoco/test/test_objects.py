# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.simulation import Simulation
from one_joint_robot import DEFAULT
from one_joint_robot import DIRECTION
from one_joint_robot import OFFSET
from one_joint_robot import URDF
import pytest

BALLAST = '<lucy_object name="ballast" xyz="1 0 0.5" size="0.2 0.4 0.1" mass="3"/>'


def test_an_object_that_the_robot_declares_falls_and_rests_on_the_floor():
    simulation = Simulation(URDF.replace("</robot>", f"{BALLAST}</robot>"))
    ballast = simulation.data.body("ballast")
    assert ballast.xpos == pytest.approx([1, 0, 0.5])
    assert simulation.model.body("ballast").mass == pytest.approx([3])
    simulation.advance_to(2.0)
    assert ballast.xpos == pytest.approx([1, 0, 0.05], abs=0.001)


def test_the_joints_start_where_the_robot_declares_it_else_at_their_default():
    start = '<lucy_start_pose Shoulder="0.3"/>'
    simulation = Simulation(URDF.replace("</robot>", f"{start}</robot>"))
    assert simulation.data.joint("Shoulder").qpos == pytest.approx([0.3])
    default = (DEFAULT - OFFSET) * DIRECTION
    assert Simulation(URDF).data.joint("Shoulder").qpos == pytest.approx([default])


def test_a_robot_that_declares_no_object_has_only_its_joints():
    assert Simulation(URDF).model.njnt == 1
