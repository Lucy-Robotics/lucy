# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco import scene
from lucy_mujoco.simulation import Simulation
import numpy as np
from one_joint_robot import DEFAULT
from one_joint_robot import DIRECTION
from one_joint_robot import EFFORT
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


ACTUATOR_MODEL = "fictional/strong"
DYNAMICS = {
    "damping": 0.3,
    "friction": 0.1,
    "armature": 0.02,
    "stiffness": 400.0,
    "velocity_gain": 2.0,
}


def pushing(urdf_xml: str) -> Simulation:
    simulation = Simulation(urdf_xml)
    (group,) = simulation.groups
    simulation.command(group, np.array([OFFSET + 1.0]), np.array([True]))
    simulation.advance_to(0.004)
    return simulation


def torque(simulation: Simulation) -> float:
    (group,) = simulation.groups
    return abs(simulation.servo_torques(group)[0])


@pytest.fixture
def declare_actuator_model(monkeypatch):
    def declare(**figures) -> str:
        monkeypatch.setattr(
            scene, "actuator_spec", {ACTUATOR_MODEL: figures}.__getitem__
        )
        return URDF.replace(
            '<param name="offset">',
            f'<param name="actuator_model">{ACTUATOR_MODEL}</param><param name="offset">',
        )

    return declare


def test_a_joint_without_a_declared_actuator_model_pushes_up_to_its_urdf_effort():
    assert torque(pushing(URDF)) == pytest.approx(EFFORT)


def test_a_declared_actuator_model_gives_the_joint_its_torque_and_dynamics(
    declare_actuator_model,
):
    simulation = pushing(declare_actuator_model(stall_torque_nm=3.0, dynamics=DYNAMICS))
    assert torque(simulation) == pytest.approx(3.0)
    assert simulation.model.dof_damping == pytest.approx([DYNAMICS["damping"]])
    assert simulation.model.dof_frictionloss == pytest.approx([DYNAMICS["friction"]])
    assert simulation.model.dof_armature == pytest.approx([DYNAMICS["armature"]])
    assert simulation.model.actuator_gainprm[0, 0] == DYNAMICS["stiffness"]


def test_an_actuator_model_of_unknown_dynamics_still_gives_its_torque(
    declare_actuator_model,
):
    assert torque(
        pushing(declare_actuator_model(stall_torque_nm=3.0))
    ) == pytest.approx(3.0)


def test_a_joint_with_neither_actuator_model_nor_effort_is_refused():
    with pytest.raises(ValueError, match="Shoulder"):
        Simulation(URDF.replace(f'effort="{EFFORT}"', 'effort="0"'))
