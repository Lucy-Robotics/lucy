# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.object_markers import object_markers
from lucy_mujoco.object_markers import object_publisher
from lucy_mujoco.simulation import Simulation
from one_joint_robot import URDF
import pytest
import rclpy
from test_objects import BALLAST


def test_an_object_is_told_to_the_panel_where_it_is_with_its_size_and_colour():
    simulation = Simulation(URDF.replace("</robot>", f"{BALLAST}</robot>"))
    simulation.advance_to(2.0)
    [marker] = object_markers(simulation)
    place, size, color = marker.pose.position, marker.scale, marker.color
    assert [place.x, place.y, place.z] == pytest.approx([1, 0, 0.05], abs=0.001)
    assert marker.pose.orientation.w == pytest.approx(1)
    assert [size.x, size.y, size.z] == pytest.approx([0.2, 0.4, 0.1])
    assert [color.r, color.g, color.b, color.a] == pytest.approx([0.8, 0.05, 0.22, 1])


def test_a_scene_without_objects_opens_no_ros_node():
    object_publisher(Simulation(URDF))()
    assert not rclpy.ok()
