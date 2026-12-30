# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import logging

from lucy_mujoco.robot_gaps import fill_gaps
from lucy_mujoco.simulation import Simulation
from one_joint_robot import URDF
import pytest

HAND = """
<link name="hand">{shapes}</link>
<joint name="Wrist" type="continuous">
  <parent link="arm"/><child link="hand"/><axis xyz="0 1 0"/>{mimic}
</joint>
</robot>
"""
KEEP_VISUALS = '<mujoco><compiler discardvisual="false"/></mujoco>'  # As stack.py writes.
BALL = '<visual><geometry><sphere radius="0.05"/></geometry></visual>'
LOST = (
    '<collision><geometry><mesh filename="file:///none/hand.glb"/></geometry></collision>'
)


def with_a_hand(shapes: str = BALL, mimic: str = "") -> str:
    hand = HAND.format(shapes=shapes, mimic=mimic)
    return URDF.replace("</robot>", KEEP_VISUALS + hand)


def test_a_robot_that_declares_everything_has_no_gap():
    assert fill_gaps(URDF, {"Shoulder"})[1] == []


def test_a_joint_that_follows_another_needs_no_motor():
    gaps = fill_gaps(with_a_hand(mimic='<mimic joint="Shoulder"/>'), {"Shoulder"})[1]
    assert not any("Wrist" in gap for gap in gaps)


def test_a_bare_link_is_shown_weighed_and_named_in_the_log(caplog):
    caplog.set_level(logging.WARNING)
    model = Simulation(with_a_hand()).model
    assert caplog.messages == [
        "links without a collision shape, they touch nothing: hand",
        "links without a mass, guessed from their shape: hand",
        "joints without a motor in the robot definition, they move freely: Wrist",
    ]
    assert model.body("hand").geomnum == 1
    assert model.body("hand").mass[0] == pytest.approx(0.52, abs=0.01)


def test_a_mesh_that_mujoco_cannot_read_is_named_and_replaced_by_the_visual(caplog):
    model = Simulation(with_a_hand(LOST + BALL)).model
    assert caplog.messages[0].endswith("/none/hand.glb")
    assert model.body("hand").geomnum == 1
