# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import logging

from lucy_mujoco.robot_gaps import fill_gaps
from lucy_mujoco.simulation import Simulation
from one_joint_robot import URDF
import pytest
from test_collada import DAE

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


BOX = '<collision><geometry><box size="0.1 0.1 0.1"/></geometry></collision>'
WEDGE = "v 0 0 0\nv {0} 0 0\nv 0 {0} 0\nv 0 0 {0}\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n"
TRIANGLES = DAE.format(shape="triangles")
FLAT = "v 0 0 0\nv 0.1 0 0\nv 0 0.1 0\nv 0.1 0.1 0\nf 1 2 3\nf 2 4 3\n"


def mesh(kind: str, file, content: str) -> str:
    file.parent.mkdir(exist_ok=True)
    file.write_text(content, encoding="utf-8")
    return f'<{kind}><geometry><mesh filename="file://{file}"/></geometry></{kind}>'


def test_two_meshes_of_the_same_name_keep_their_own_shape(tmp_path):
    large = mesh("collision", tmp_path / "left/finger.obj", WEDGE.format(0.1))
    small = mesh("collision", tmp_path / "right/finger.obj", WEDGE.format(0.05))
    masses = [Simulation(with_a_hand(large + small)).model.body("hand").mass[0]]
    masses += [
        Simulation(with_a_hand(shape)).model.body("hand").mass[0]
        for shape in (large, small)
    ]
    assert masses[0] == pytest.approx(masses[1] + masses[2])
    assert masses[1] == pytest.approx(8 * masses[2])


@pytest.mark.parametrize(
    ("kind", "other_shape", "mass_kg"),
    [
        pytest.param("visual", BOX, 1.0, id="drawn over a box that weighs the link"),
        pytest.param("visual", "", 0.01, id="alone"),
        pytest.param("collision", "", 0.01, id="touched"),
    ],
)
def test_a_flat_mesh_loads_on_a_link_without_a_mass(
    tmp_path, kind, other_shape, mass_kg
):
    flat = mesh(kind, tmp_path / "flat.obj", FLAT)
    model = Simulation(with_a_hand(flat + other_shape)).model
    assert model.body("hand").mass[0] == pytest.approx(mass_kg)


def test_a_mesh_weighs_its_link_by_its_volume_even_if_another_link_only_draws_it(
    tmp_path,
):
    wedge = mesh("visual", tmp_path / "wedge.obj", WEDGE.format(0.1))
    drawn_on_the_arm = with_a_hand(wedge).replace(
        '<link name="arm">', f'<link name="arm">{wedge}'
    )
    model = Simulation(drawn_on_the_arm).model
    assert model.body("hand").mass[0] == pytest.approx(1000 * 0.1**3 / 6)


@pytest.mark.parametrize(
    ("file", "content", "reason"),
    [
        ("part.dae", DAE.format(shape="polylist"), "<polylist> is not read"),
        ("part.dae", "<COLLADA>", "no element found"),
        ("part.dae", TRIANGLES.replace("#part", "#gone"), "#gone"),
        ("part.dae", TRIANGLES.replace("#points", "#gone"), "not valid"),
        ("part.dae", TRIANGLES.replace("0 7 1", "9 7 1"), "index 9"),
        ("part.stl", "broken", "stl"),
    ],
    ids=[
        *("polylist", "cut xml", "unknown geometry", "unknown points"),
        *("unknown corner", "broken stl"),
    ],
)
def test_a_refused_mesh_is_left_out_and_its_reason_logged(
    tmp_path, caplog, file, content, reason
):
    part = mesh("visual", tmp_path / file, content)
    model = Simulation(with_a_hand(part + BOX)).model
    assert model.body("hand").geomnum == 1
    assert f"{tmp_path / file}: " in caplog.messages[0]
    assert reason in caplog.messages[0].lower()
