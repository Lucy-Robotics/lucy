# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.simulation import Simulation
import numpy as np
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


def test_a_start_angle_past_the_limit_of_its_joint_starts_at_the_limit():
    start = '<lucy_start_pose Shoulder="1.6"/>'
    simulation = Simulation(URDF.replace("</robot>", f"{start}</robot>"))
    assert simulation.data.joint("Shoulder").qpos == pytest.approx([1.5])
    free = URDF.replace('type="revolute"', 'type="continuous"').replace(
        ' lower="-1.5" upper="1.5"', ""
    )
    simulation = Simulation(free.replace("</robot>", f"{start}</robot>"))
    assert simulation.data.joint("Shoulder").qpos == pytest.approx([1.6])


def test_an_object_returns_when_the_robot_is_back_at_its_start_pose_or_blocked_away():
    start = '<lucy_start_pose Shoulder="0.3"/>'
    simulation = Simulation(URDF.replace("</robot>", f"{BALLAST}{start}</robot>"))
    (group,) = simulation.groups
    ballast = simulation.data.joint(simulation.model.body("ballast").jntadr[0])
    place = ballast.qpos.copy()

    def send(angle, seconds):
        goal = group.servo_angles(np.array([angle]))
        simulation.command(group, goal, np.array([True]))
        end = simulation.time_s + seconds
        while simulation.time_s < end:
            simulation.advance_to(simulation.time_s + 0.01)

    send(0, 1)
    assert ballast.qpos[2] == pytest.approx(0.05, abs=0.001)
    send(0.298, 0.2)
    assert ballast.qpos[2] == pytest.approx(0.05, abs=0.001)
    send(0.3, 0.2)
    assert ballast.qpos[2] > place[2] - 0.2
    send(0.6, 1)
    too_heavy_to_turn = 1e6
    simulation.model.dof_armature[simulation.model.joint("Shoulder").dofadr] = too_heavy_to_turn
    send(0.3, 0.2)
    assert ballast.qpos[2] == pytest.approx(0.05, abs=0.001)
    send(0.3, 0.12)
    assert ballast.qpos == pytest.approx(place, abs=0.01)
    assert simulation.data.joint("Shoulder").qpos == pytest.approx([0.3], abs=0.05)


def test_a_robot_that_declares_no_object_has_only_its_joints():
    assert Simulation(URDF).model.njnt == 1
