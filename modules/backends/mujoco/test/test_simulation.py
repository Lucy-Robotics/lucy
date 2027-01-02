# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import re

from lucy_mujoco import scene
from lucy_mujoco.simulation import Simulation
import numpy as np
from one_joint_robot import DEFAULT
from one_joint_robot import DIRECTION
from one_joint_robot import EFFORT
from one_joint_robot import OFFSET
from one_joint_robot import URDF
import pytest
import yaml

DRIVER = Path(__file__).resolve().parents[2] / "hardware/drivers/feetech"
FEETECH = DRIVER / "actuators.yaml"
GRAVITY = 9.81
ARM_M = 0.2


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


def with_a_hand(xyz: str) -> str:
    return URDF.replace(
        '<link name="root"/>',
        f"""
        <link name="root"/>
        <link name="hand">
          <inertial>
            <mass value="0.01"/>
            <inertia ixx="0.001" iyy="0.001" izz="0.001" ixy="0" ixz="0" iyz="0"/>
          </inertial>
          <collision><geometry><box size="0.1 0.1 0.1"/></geometry></collision>
        </link>
        <joint name="arm_to_hand" type="fixed">
          <origin xyz="{xyz}"/><parent link="arm"/><child link="hand"/>
        </joint>
        """,
    )


def test_links_that_overlap_at_the_default_pose_do_not_push_their_servo_away():
    simulation = Simulation(with_a_hand("0.04 0 0"))
    (group,) = simulation.groups
    simulation.command(group, group.default, np.array([True]))
    simulation.advance_to(1.0)
    assert simulation.servo_angles(group) == pytest.approx([DEFAULT], abs=0.005)
    assert simulation.data.ncon == 0


def swinging_into_a_wall(*self_collide_false: str) -> Simulation:
    """Swing the arm into a wall that it does not touch at rest."""
    tags = "".join(
        f'<gazebo reference="{link}"><self_collide>false</self_collide></gazebo>'
        for link in self_collide_false
    )
    urdf = URDF.replace(
        '<link name="root"/>',
        f"""
        <link name="root"/>
        <link name="wall">
          <collision><geometry><box size="0.1 0.1 0.1"/></geometry></collision>
        </link>
        <joint name="root_to_wall" type="fixed">
          <origin xyz="0.05 0 0.8"/><parent link="root"/><child link="wall"/>
        </joint>
        {tags}
        """,
    )
    simulation = Simulation(urdf)
    (group,) = simulation.groups
    simulation.command(group, group.servo_angles(np.array([1.4])), np.array([True]))
    simulation.advance_to(2.0)
    return simulation


@pytest.mark.parametrize("declared", [(), ("arm",), ("wall",)])
def test_links_collide_while_one_of_them_may(declared):
    assert swinging_into_a_wall(*declared).data.joint("Shoulder").qpos < 1.2


def test_links_that_both_refuse_self_collisions_cross_each_other():
    simulation = swinging_into_a_wall("arm", "wall")
    assert simulation.data.joint("Shoulder").qpos == pytest.approx(1.4, abs=0.02)


def test_a_link_on_the_floor_at_the_default_pose_still_touches_it():
    assert Simulation(with_a_hand("0 0 -1.2")).data.ncon > 0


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
    return abs(simulation.data.actuator_force[0])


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


def test_a_declared_actuator_model_replaces_the_effort_of_the_urdf(
    declare_actuator_model,
):
    urdf = declare_actuator_model(stall_torque_nm=3.0)
    simulation = pushing(urdf.replace(f'effort="{EFFORT}"', 'effort="1"'))
    assert abs(simulation.data.qfrc_actuator[0]) == pytest.approx(3.0)


def test_a_released_joint_keeps_the_damping_of_its_urdf():
    simulation = Simulation(
        URDF.replace("<limit effort", '<dynamics damping="0.7"/><limit effort')
    )
    (group,) = simulation.groups
    simulation.command(group, group.default, np.array([False]))
    assert simulation.model.dof_damping == pytest.approx([0.7])


def test_an_actuator_model_of_unknown_dynamics_still_gives_its_torque(
    declare_actuator_model,
):
    assert torque(
        pushing(declare_actuator_model(stall_torque_nm=3.0))
    ) == pytest.approx(3.0)


@pytest.mark.parametrize(
    ("load_nm", "falls"),
    [
        pytest.param(0.24, False, id="just under what the gears hold"),
        pytest.param(0.26, True, id="just over"),
    ],
)
def test_a_released_12_v_servo_moves_only_when_the_load_overcomes_its_gears(
    declare_actuator_model, load_nm, falls
):
    servo = yaml.safe_load(FEETECH.read_text(encoding="utf-8"))["sts3215"]
    urdf = declare_actuator_model(**servo["variants"]["12v_345"])
    level_load_nm = load_nm / np.cos(DEFAULT - OFFSET)
    arm_kg = level_load_nm / (GRAVITY * ARM_M)
    simulation = Simulation(
        urdf.replace('<mass value="0.6"/>', f'<mass value="{arm_kg}"/>')
    )
    (group,) = simulation.groups
    simulation.command(group, group.default, np.array([False]))
    simulation.advance_to(10.0)
    moved_deg = np.degrees(abs(simulation.servo_angles(group)[0] - DEFAULT))
    assert moved_deg > 1 if falls else moved_deg < 0.1


def sts3215(variant: str) -> dict:
    servos = yaml.safe_load(FEETECH.read_text(encoding="utf-8"))
    return servos["sts3215"]["variants"][variant]


@pytest.mark.parametrize(
    ("variant", "volts", "kt", "ohms", "error_gain_ratio"),
    [("12v_345", 12, 2.2617, 4.1581, 1.0737), ("7v4_345", 7.4, 1.2753, 2.7534, 1.1617)],
)
def test_the_figures_of_a_servo_follow_the_registers_that_lucy_writes(
    variant, volts, kt, ohms, error_gain_ratio
):
    gains = (DRIVER / "src/feetech/gains.rs").read_text(encoding="utf-8")
    p_gain = int(re.search(r"SO101: Self = Self \{ p: (\d+)", gains)[1])
    acceleration = int(re.search(r"pub const MAXIMUM_ACCELERATION: u8 = (\d+)", gains)[1])
    load_per_rad = 0.166 * error_gain_ratio * p_gain
    figures = {
        "load_per_rad": load_per_rad,
        "stiffness": load_per_rad * volts * kt / ohms,
        "velocity_gain": kt**2 / ohms,
        "goal_acceleration": acceleration * 100 * 2 * np.pi / 4096,
    }
    dynamics = sts3215(variant)["dynamics"]
    for name, value in figures.items():
        assert dynamics[name] == pytest.approx(value, rel=0.001), name


@pytest.mark.parametrize("gain", [1, 0.5])
@pytest.mark.parametrize(
    ("error_deg", "load"), [(2, 0.1), (5, 0.25), (10, 0.5), (30, 1)]
)
def test_the_load_grows_with_how_far_the_goal_is_behind_an_obstacle(
    declare_actuator_model, error_deg, load, gain
):
    urdf = declare_actuator_model(**sts3215("12v_345"))
    simulation = Simulation(
        urdf.replace('<param name="scale">1<', f'<param name="scale">{gain}<')
    )
    (group,) = simulation.groups
    simulation.model.jnt_range[0] = np.radians([-1, 0]) + simulation.data.qpos[0]
    goal = group.default + DIRECTION * np.radians(error_deg)
    simulation.command(group, goal, np.array([True]))
    simulation.advance_to(3.0)
    assert np.abs(simulation.servo_loads(group)) == pytest.approx(load, abs=0.02)


@pytest.mark.parametrize("gain", [1, 0.5])
def test_a_servo_ramps_its_goal_and_brakes_to_stop_on_it(declare_actuator_model, gain):
    figures = sts3215("12v_345")
    urdf = declare_actuator_model(**figures)
    simulation = Simulation(
        urdf.replace('<param name="scale">1<', f'<param name="scale">{gain}<')
    )
    (group,) = simulation.groups
    simulation.command(group, group.default + 1.0, np.array([True]))
    (start,) = simulation.data.qpos
    times, ramp, angles = [0.0], [start], []
    for tick in range(1, 200):
        simulation.advance_to(tick * 0.005)
        times.append(simulation.time_s)
        ramp.append(simulation.data.ctrl[0])
        angles.append(simulation.data.qpos[0])
    speeds = np.abs(np.diff(ramp) / np.diff(times)) / gain
    assert speeds[0] < 0.5
    assert speeds.max() == pytest.approx(figures["dynamics"]["goal_speed"], rel=0.01)
    assert np.abs(ramp[-1] - start) == pytest.approx(gain)
    assert np.abs(np.array(ramp) - start).max() < 1.001 * gain
    assert np.abs(angles[-1] - start) == pytest.approx(gain, abs=0.05)


def test_a_released_servo_that_starts_to_move_drops_fast(declare_actuator_model):
    servo = yaml.safe_load(FEETECH.read_text(encoding="utf-8"))["sts3215"]
    simulation = Simulation(declare_actuator_model(**servo["variants"]["12v_345"]))
    (group,) = simulation.groups
    simulation.command(group, group.default, np.array([False]))
    simulation.advance_to(0.4)
    assert abs(simulation.data.qvel[0]) > np.radians(120)
    assert simulation.model.dof_frictionloss[0] == pytest.approx(0.176)


def test_a_geared_joint_gets_the_torque_and_the_dynamics_of_its_servo_at_the_joint(
    declare_actuator_model,
):
    urdf = declare_actuator_model(
        stall_torque_nm=3.0,
        dynamics={
            **DYNAMICS,
            "moving_friction": 0.06,
            "moving_rad_s": 0.2,
        },
    ).replace('<param name="scale">1<', '<param name="scale">0.5<')
    simulation = pushing(urdf)
    assert torque(simulation) == pytest.approx(6.0)
    model = simulation.model
    assert model.dof_damping == pytest.approx([DYNAMICS["damping"] * 4])
    assert model.dof_armature == pytest.approx([DYNAMICS["armature"] * 4])
    assert model.dof_frictionloss == pytest.approx([DYNAMICS["friction"] * 2])
    assert model.actuator_gainprm[0, 0] == pytest.approx(DYNAMICS["stiffness"] * 4)
    assert model.actuator_biasprm[0, 2] == pytest.approx(
        -DYNAMICS["velocity_gain"] * 4
    )
    (group,) = simulation.groups
    share = simulation.servo_torques(group) / 3.0
    assert simulation.servo_loads(group) == pytest.approx(share)
    simulation.command(group, group.default, np.array([False]))
    simulation.data.qvel[0] = 0.11
    simulation.advance_to(simulation.time_s + model.opt.timestep)
    assert model.dof_frictionloss == pytest.approx([0.06 * 2])


def test_the_current_gives_back_the_torque_as_the_driver_computes_it(
    declare_actuator_model,
):
    stall_nm, stall_a, no_load_a = 3.0, 2.5, 0.2
    urdf = declare_actuator_model(
        stall_torque_nm=stall_nm, stall_current_a=stall_a, no_load_current_a=no_load_a
    )
    simulation = Simulation(urdf)
    (group,) = simulation.groups
    simulation.command(group, group.default, np.array([True]))
    simulation.advance_to(2.0)
    effort = simulation.servo_torques(group)
    amps = simulation.servo_currents(group)
    assert np.abs(effort) > 0.5
    driver_effort = np.sign(amps) * (np.abs(amps) - no_load_a) * stall_nm / stall_a
    assert driver_effort == pytest.approx(effort)
    assert simulation.servo_loads(group) == pytest.approx(effort / stall_nm)


def test_the_load_stays_steady_while_a_slider_moves_the_goal_in_jumps():
    simulation = Simulation(URDF)
    (group,) = simulation.groups
    jump_s, jump_rad = 0.05, np.radians(1)
    loads, torques = [], []
    for tick in range(400):
        time_s = tick * 0.005
        goal = group.default + int(time_s / jump_s) * jump_rad
        simulation.command(group, goal, np.array([True]))
        simulation.advance_to(time_s)
        if time_s > 1:
            loads.append(simulation.servo_loads(group)[0])
            torques.append(torque(simulation))
    assert np.ptp(torques) > 0.5 * EFFORT
    assert np.ptp(loads) < 0.25


def test_a_servo_without_torque_draws_nothing(declare_actuator_model):
    urdf = declare_actuator_model(
        stall_torque_nm=3.0, stall_current_a=2.5, no_load_current_a=0.2
    )
    simulation = Simulation(urdf)
    (group,) = simulation.groups
    simulation.command(group, group.default, np.array([False]))
    simulation.advance_to(0.1)
    assert simulation.servo_currents(group) == [0.0]
    assert simulation.servo_loads(group) == [0.0]


def test_a_servo_of_unknown_figures_reports_no_current():
    simulation = pushing(URDF)
    (group,) = simulation.groups
    assert np.isnan(simulation.servo_currents(group)).all()
    assert np.abs(simulation.servo_loads(group)) > 0


def test_a_joint_with_neither_actuator_model_nor_effort_is_refused():
    with pytest.raises(ValueError, match="Shoulder"):
        Simulation(URDF.replace(f'effort="{EFFORT}"', 'effort="0"'))
