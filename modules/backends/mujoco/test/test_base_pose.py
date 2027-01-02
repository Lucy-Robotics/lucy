# Copyright 2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.base_pose import base_pose
from lucy_mujoco.base_pose import base_pose_publisher
from lucy_mujoco.simulation import Simulation
import mujoco
from one_joint_robot import URDF
import pytest
import rclpy


def free_robot(tmp_path):
    scene = tmp_path / "scene.xml"
    scene.write_text(
        '<mujoco><worldbody><body name="root" pos="0 0 2"><joint type="free"/></body>'
        "</worldbody></mujoco>",
        encoding="utf-8",
    )
    return Simulation(
        URDF.replace("</robot>", f'<lucy_scene file="{scene.as_posix()}"/></robot>')
    )


def test_the_panel_is_told_where_a_free_base_is(tmp_path):
    simulation = free_robot(tmp_path)
    simulation.data.joint(0).qpos[:] = [0.1, -0.2, 1.5, 0.6, 0, 0.8, 0]
    mujoco.mj_forward(simulation.model, simulation.data)
    message = base_pose(simulation)
    place, turn = message.pose.pose.position, message.pose.pose.orientation
    assert [place.x, place.y, place.z] == pytest.approx([0.1, -0.2, 1.5])
    assert [turn.w, turn.x, turn.y, turn.z] == pytest.approx([0.6, 0, 0.8, 0])
    assert (message.header.frame_id, message.child_frame_id) == ("odom", "root")


def test_a_fixed_robot_opens_no_ros_node():
    base_pose_publisher(Simulation(URDF))()
    assert not rclpy.ok()
