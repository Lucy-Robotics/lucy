# Copyright 2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.simulation import Simulation
import mujoco
import numpy as np
from one_joint_robot import URDF
import pytest

STRAP_M = 0.3
HOOK_Z_M = 2.0
LINK_TOP_M = 1.1
BASE_WEIGHT_N = 1.6 * 9.81

SCENE = f"""
<mujoco>
  <worldbody>
    <body name="stand">
      <geom name="beam" type="capsule" size="0.02" fromto="-0.5 0 {HOOK_Z_M} 0.5 0 {HOOK_Z_M}"/>
      <site name="hook" pos="0 0 {HOOK_Z_M}"/>
    </body>
    <body name="root" pos="0 0 0.5">
      <joint type="free" damping="2"/>
    </body>
    <body name="base">
      <site name="ring" pos="0 0 {LINK_TOP_M}"/>
    </body>
  </worldbody>
  <tendon>
    <spatial name="strap" limited="true" range="0 {STRAP_M}" width="0.01">
      <site site="hook"/><site site="ring"/>
    </spatial>
  </tendon>
</mujoco>
"""


@pytest.fixture
def hanging(tmp_path):
    scene = tmp_path / "scene.xml"
    scene.write_text(SCENE, encoding="utf-8")
    return Simulation(
        URDF.replace("</robot>", f'<lucy_scene file="{scene.as_posix()}"/></robot>')
    )


def test_the_scene_of_a_robot_holds_it_by_its_strap(hanging):
    hanging.advance_to(20.0)
    base = hanging.data.body("root").xpos
    assert base[2] == pytest.approx(HOOK_Z_M - STRAP_M - LINK_TOP_M, abs=0.02)
    assert np.abs(hanging.data.qvel[:6]).max() < 0.01
    assert not hanging.data.warning.number.any()


def test_a_strap_pulls_but_never_pushes(hanging):
    base = hanging.data.joint(0)
    base.qpos[2] += 0.1
    mujoco.mj_forward(hanging.model, hanging.data)
    assert base.qacc[2] == pytest.approx(-9.81, abs=0.1)


def test_the_robot_touches_the_stand_of_its_scene(hanging):
    hanging.data.joint(0).qpos[:3] = [0, 0, HOOK_Z_M - 1]
    mujoco.mj_forward(hanging.model, hanging.data)
    beam = hanging.model.body("scene/stand").id
    touched = {
        int(body) for body in hanging.model.geom_bodyid[hanging.data.contact.geom].flat
    }
    assert beam in touched


def test_a_servo_moves_its_joint_on_a_hanging_robot(hanging):
    (group,) = hanging.groups
    goal = group.servo_angles(np.array([0.3]))
    hanging.command(group, goal, np.array([True]))
    hanging.advance_to(5.0)
    assert hanging.servo_angles(group) == pytest.approx(goal, abs=0.02)


def test_a_robot_without_a_scene_keeps_its_base_fixed():
    simulation = Simulation(URDF)
    assert simulation.model.ntendon == 0
    assert mujoco.mjtJoint.mjJNT_FREE not in simulation.model.jnt_type
