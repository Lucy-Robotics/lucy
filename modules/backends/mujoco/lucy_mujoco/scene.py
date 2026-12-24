# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""The MuJoCo model of a robot, built from its URDF: one description for every backend."""

from __future__ import annotations

from collections.abc import Iterable

from lucy_config_generator.actuators import actuator_spec
import mujoco

# shortcut: every joint gets this servo, read it per joint once the robots declare `motor:`.
SERVO = "sts3215/12v_345"
# Dynamics of that servo in the SO-101 model of its makers (Apache-2.0):
# https://github.com/TheRobotStudio/SO-ARM100/blob/main/Simulation/SO101/so101_new_calib.xml
SERVO_DAMPING = 0.60
SERVO_FRICTION = 0.052
SERVO_ARMATURE = 0.028
SERVO_STIFFNESS = 998.22
SERVO_VELOCITY_GAIN = 2.731


def build_model(urdf_xml: str, servo_joints: Iterable[str]) -> mujoco.MjModel:
    """Compile the robot on a floor, with a position servo on each of ``servo_joints``."""
    # MuJoCo opens mesh paths, not URIs.
    spec = mujoco.MjSpec.from_string(urdf_xml.replace("file://", ""))
    # Keeps the base a body of its own, which _ignore_contacts_across_joints needs.
    spec.compiler.fusestatic = False
    # Stays stable with stiff servos on links this light.
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    _ignore_contacts_across_joints(spec)
    _add_floor_and_light(spec)
    for name in servo_joints:
        _add_servo(spec, name)
    return spec.compile()


def _ignore_contacts_across_joints(spec: mujoco.MjSpec) -> None:
    """
    Let the two links of a joint overlap, as their meshes do.

    MuJoCo already does it, except for a link whose parent is fixed to the world.
    """
    for joint in spec.joints:
        link = joint.parent
        if link.parent.name != "world":
            spec.add_exclude(bodyname1=link.parent.name, bodyname2=link.name)


def _add_floor_and_light(spec: mujoco.MjSpec) -> None:
    spec.worldbody.add_geom(
        name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0, 0, 0.05]
    )
    spec.worldbody.add_light(pos=[0, 0, 3], dir=[0, 0, -1])


def _add_servo(spec: mujoco.MjSpec, name: str) -> None:
    joint = spec.joint(name)
    joint.damping = [SERVO_DAMPING, 0, 0]
    joint.frictionloss = SERVO_FRICTION
    joint.armature = SERVO_ARMATURE
    stall_torque = actuator_spec(SERVO)["stall_torque_nm"]
    servo = spec.add_actuator(
        name=name,
        target=name,
        trntype=mujoco.mjtTrn.mjTRN_JOINT,
        forcelimited=True,
        forcerange=[-stall_torque, stall_torque],
    )
    servo.set_to_position(kp=SERVO_STIFFNESS, kv=SERVO_VELOCITY_GAIN)
