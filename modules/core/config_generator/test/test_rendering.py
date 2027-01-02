# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import xml.etree.ElementTree as ET

from lucy_config_generator.controller_names import controllers_to_spawn
from lucy_config_generator.rendering import jinja_env
from lucy_config_generator.rendering import render_controllers
from lucy_config_generator.ros2_control import CommandInterface
from lucy_config_generator.ros2_control import Controller
from lucy_config_generator.ros2_control import ControlSystem
from lucy_config_generator.ros2_control import Joint
import pytest
import yaml


def test_a_velocity_controller_needs_no_torque_control(tmp_path):
    wheels = Controller(
        name="wheels_controller",
        controller_type="velocity_controllers/JointGroupVelocityController",
        parameters=(("joints", ("left_wheel", "right_wheel")),),
    )
    path = tmp_path / "controllers.yaml"
    path.write_text(render_controllers(50, [wheels]), encoding="utf-8")
    assert yaml.safe_load(path.read_text(encoding="utf-8")) == {
        "controller_manager": {
            "ros__parameters": {
                "update_rate": 50,
                "joint_state_broadcaster": {
                    "type": "joint_state_broadcaster/JointStateBroadcaster"
                },
                "wheels_controller": {
                    "type": "velocity_controllers/JointGroupVelocityController"
                },
            }
        },
        "joint_state_broadcaster": {"ros__parameters": {}},
        "wheels_controller": {
            "ros__parameters": {"joints": ["left_wheel", "right_wheel"]}
        },
    }
    assert controllers_to_spawn(path) == [
        "joint_state_broadcaster",
        "wheels_controller",
    ]


@pytest.mark.parametrize(
    "value",
    [
        {"left_wheel": {"p": 1.0}},
        "on",
        "a: b",
        "it's <left> & right",
        True,
        2,
        [],
        [0.5],
    ],
    ids=str,
)
def test_a_controller_parameter_keeps_its_value_and_its_type(value):
    wheels = Controller(
        name="wheels_controller",
        controller_type="velocity_controllers/JointGroupVelocityController",
        parameters=(("option", value),),
    )
    data = yaml.safe_load(render_controllers(50, [wheels]))
    assert data["wheels_controller"]["ros__parameters"] == {"option": value}


def test_the_template_of_a_caller_picks_its_plugin_and_shares_the_joints(tmp_path):
    (tmp_path / "base.xacro.j2").write_text(
        '{% from "ros2_control_joint.xacro.j2" import control_joint %}\n'
        '<ros2_control name="{{ system.name }}" type="system">\n'
        "<hardware><plugin>some/Plugin</plugin></hardware>\n"
        "{% for joint in system.joints %}\n"
        "{{ control_joint(joint) }}\n"
        "{% endfor %}\n"
        "</ros2_control>\n",
        encoding="utf-8",
    )
    wheel = Joint(
        name="left_wheel",
        params=(("radius", 0.05),),
        command_interfaces=(CommandInterface("velocity", 0.0, 2.5),),
        state_interfaces=("velocity",),
    )
    text = (
        jinja_env(tmp_path)
        .get_template("base.xacro.j2")
        .render(system=ControlSystem(name="base", joints=(wheel,)))
    )
    assert ET.canonicalize(text, strip_text=True) == (
        '<ros2_control name="base" type="system">'
        "<hardware><plugin>some/Plugin</plugin></hardware>"
        '<joint name="left_wheel"><param name="radius">0.05</param>'
        '<command_interface name="velocity"><param name="min">0.0</param>'
        '<param name="max">2.5</param></command_interface>'
        '<state_interface name="velocity"></state_interface></joint>'
        "</ros2_control>"
    )
