# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""The MuJoCo model of a robot, built from its URDF: one description for every backend."""

from __future__ import annotations

from collections.abc import Mapping

from lucy_config_generator.motors import motor_spec
import mujoco

# For a joint whose motor is unknown: the error, in radians, that calls for its full torque.
FULL_TORQUE_ERROR = 0.02
# Rotor inertia that keeps the lightest links steady, in kg m2: an eyelid has 1e-7.
ARMATURE = 0.01


def build_model(urdf_xml: str, motors: Mapping[str, str | None]) -> mujoco.MjModel:
    """Compile the robot on a floor, with a position servo on each joint of ``motors``."""
    # MuJoCo opens mesh paths, not URIs.
    spec = mujoco.MjSpec.from_string(urdf_xml.replace("file://", ""))
    # Keeps the base a body of its own, which _ignore_contacts_across_joints needs.
    spec.compiler.fusestatic = False
    # Stays stable with stiff servos on links this light.
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    _ignore_contacts_across_joints(spec)
    _add_floor_and_light(spec)
    for name, motor in motors.items():
        _add_servo(spec, name, motor)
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


def _add_servo(spec: mujoco.MjSpec, name: str, motor: str | None) -> None:
    joint = spec.joint(name)
    figures = motor_spec(motor) if motor else {}
    # Without a motor, the effort limit of the URDF.
    max_torque = figures.get("stall_torque_nm", joint.actfrcrange[1])
    if max_torque <= 0:
        raise ValueError(f"joint {name}: no motor declared and no effort in its URDF")
    servo = spec.add_actuator(
        name=name,
        target=name,
        trntype=mujoco.mjtTrn.mjTRN_JOINT,
        forcelimited=True,
        forcerange=[-max_torque, max_torque],
    )
    if dynamics := figures.get("dynamics"):
        joint.damping = [dynamics["damping"], 0, 0]
        joint.frictionloss = dynamics["friction"]
        joint.armature = dynamics["armature"]
        servo.set_to_position(kp=dynamics["stiffness"], kv=dynamics["velocity_gain"])
    else:
        joint.armature = ARMATURE
        servo.set_to_position(kp=max_torque / FULL_TORQUE_ERROR, dampratio=1)
