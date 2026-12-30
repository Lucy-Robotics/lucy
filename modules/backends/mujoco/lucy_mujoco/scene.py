# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Mapping
import logging
import math

from lucy_config_generator.actuators import actuator_spec
import mujoco

log = logging.getLogger(__name__)

# Without an actuator model, the error that calls for the joint's full torque.
FULL_TORQUE_ERROR_RAD = 0.02
# Keeps the lightest links steady: an eyelid has 1e-7.
ARMATURE_KG_M2 = 0.01
# MuJoCo's softer default lets a joint held by friction slide slowly under its load:
# https://mujoco.readthedocs.io/en/stable/modeling.html#friction
FRICTION_IMPEDANCE = 0.9999


def build_model(
    urdf_xml: str, actuator_models: Mapping[str, str | None]
) -> mujoco.MjModel:
    # MuJoCo opens mesh paths, not URIs.
    spec = mujoco.MjSpec.from_string(urdf_xml.replace("file://", ""))
    # Keeps the base a body of its own, which _ignore_contacts_across_joints needs.
    spec.compiler.fusestatic = False
    # Stays stable with stiff servos on links this light.
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    _ignore_contacts_across_joints(spec)
    _add_floor_and_light(spec)
    for name, actuator_model in actuator_models.items():
        _add_servo(spec, name, actuator_model)
    return spec.compile()


def _ignore_contacts_across_joints(spec: mujoco.MjSpec) -> None:
    # MuJoCo lets the links of a joint overlap, except a link whose parent is fixed to the world.
    for joint in spec.joints:
        link = joint.parent
        if link.parent.name != "world":
            spec.add_exclude(bodyname1=link.parent.name, bodyname2=link.name)


def _add_floor_and_light(spec: mujoco.MjSpec) -> None:
    spec.worldbody.add_geom(
        name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0, 0, 0.05]
    )
    spec.worldbody.add_light(pos=[0, 0, 3], dir=[0, 0, -1])


def stall_and_no_load_amps(actuator_model: str | None) -> tuple[float, float]:
    """Return NaN when no installed driver gives the figures of the servo."""
    figures = actuator_spec(actuator_model) if actuator_model else {}
    return (
        figures.get("stall_current_a", math.nan),
        figures.get("no_load_current_a", math.nan),
    )


def released_dynamics(actuator_model: str | None) -> tuple[float, float, float]:
    """Return the damping without power, the friction once moving and the speed it starts at."""
    figures = actuator_spec(actuator_model) if actuator_model else {}
    dynamics = figures.get("dynamics", {})
    return (
        dynamics.get("released_damping", dynamics.get("damping", 0.0)),
        dynamics.get("moving_friction", 0.0),
        dynamics.get("moving_rad_s", math.inf),
    )


def _add_servo(spec: mujoco.MjSpec, name: str, actuator_model: str | None) -> None:
    joint = spec.joint(name)
    figures = actuator_spec(actuator_model) if actuator_model else {}
    if actuator_model and not figures:
        log.warning(
            "joint %s: no installed driver describes %s, using its URDF limits",
            name,
            actuator_model,
        )
    # actfrcrange holds the effort limit of the URDF.
    max_torque = figures.get("stall_torque_nm", joint.actfrcrange[1])
    if max_torque <= 0:
        raise ValueError(
            f"joint {name}: no actuator model declared and no effort in its URDF"
        )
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
        joint.solimp_friction[:2] = FRICTION_IMPEDANCE
        joint.armature = dynamics["armature"]
        servo.set_to_position(kp=dynamics["stiffness"], kv=dynamics["velocity_gain"])
    else:
        joint.armature = ARMATURE_KG_M2
        servo.set_to_position(kp=max_torque / FULL_TORQUE_ERROR_RAD, dampratio=1)
