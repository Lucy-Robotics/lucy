# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Sequence
import logging
import math
import xml.etree.ElementTree as ET

from lucy_config_generator.actuators import actuator_spec
from lucy_mujoco.objects import add_objects
from lucy_mujoco.robot_gaps import fill_gaps
from lucy_mujoco.servo_group import ServoGroup
import mujoco

log = logging.getLogger(__name__)

# Without an actuator model, the error that calls for the joint's full torque.
FULL_TORQUE_ERROR_RAD = 0.02
# Keeps the lightest links steady: an eyelid has 1e-7.
ARMATURE_KG_M2 = 0.01
GUESSED_DENSITY_KG_M3 = 1000
LEAST_MASS_KG = 1e-4
LEAST_INERTIA_KG_M2 = 1e-9
# MuJoCo's softer default lets a joint held by friction slide slowly under its load:
# https://mujoco.readthedocs.io/en/stable/modeling.html#friction
FRICTION_IMPEDANCE = 0.9999
# The viewer of MuJoCo hides this group until its key, 3, is pressed.
COLLISION_GROUP = 3
# A joint turns by the gain of its servo's angle: the power of that gain which divides each
# figure of the servo to give the one of the joint.
DYNAMICS_GAIN_POWERS = {
    "damping": 2,
    "released_damping": 2,
    "friction": 1,
    "moving_friction": 1,
    "moving_rad_s": -1,
    "armature": 2,
    "stiffness": 2,
    "velocity_gain": 2,
    "measured_stiffness": 2,
    "measured_velocity_gain": 2,
}


def build_model(urdf_xml: str, groups: Sequence[ServoGroup]) -> mujoco.MjModel:
    driven_joints = {name for group in groups for name in group.joints}
    loadable_urdf, gaps, meshes = fill_gaps(urdf_xml, driven_joints)
    for gap in gaps:
        log.warning("%s", gap)
    spec = mujoco.MjSpec.from_string(loadable_urdf)
    for mesh in spec.meshes:
        for field, value in meshes[mesh.file].items():
            setattr(mesh, field, value)
        # MuJoCo refuses a mesh without volume, as a flat cover, unless it is a shell.
        mesh.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
    _weigh_links_without_inertia(spec)
    # A moving link without a mass nor a shape, such as a steering pivot.
    spec.compiler.boundmass = LEAST_MASS_KG
    spec.compiler.boundinertia = LEAST_INERTIA_KG_M2
    # Keeps the base a body of its own, which _ignore_contacts_across_joints needs.
    spec.compiler.fusestatic = False
    # Stays stable with stiff servos on links this light.
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    _draw_visuals_instead_of_collisions(spec)
    _ignore_contacts_across_joints(spec)
    _apply_self_collide(spec, urdf_xml)
    _ignore_contacts_at_default_pose(spec, groups)
    _add_floor_and_light(spec)
    add_objects(spec, urdf_xml)
    gripper_joints = _gripper_joints(spec, urdf_xml)
    for group in groups:
        for name, actuator_model, gain in zip(
            group.joints, group.actuator_models, group.gain
        ):
            _add_servo(spec, name, actuator_model, gain, name in gripper_joints)
    return spec.compile()


def _weigh_links_without_inertia(spec: mujoco.MjSpec) -> None:
    for body in spec.bodies:
        if body.explicitinertial:
            continue
        weighed = [geom for geom in body.geoms if geom.contype]
        if not weighed:
            weighed = body.geoms
            for geom in weighed:
                geom.density = GUESSED_DENSITY_KG_M3
        for geom in weighed:
            if geom.type == mujoco.mjtGeom.mjGEOM_MESH:
                # The exact volume of an open part can be null, which MuJoCo refuses.
                mesh = spec.mesh(geom.meshname)
                mesh.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_CONVEX


def _draw_visuals_instead_of_collisions(spec: mujoco.MjSpec) -> None:
    for body in spec.bodies:
        if any(not geom.contype for geom in body.geoms):
            for geom in body.geoms:
                if geom.contype:
                    geom.group = COLLISION_GROUP


def _ignore_contacts_across_joints(spec: mujoco.MjSpec) -> None:
    # MuJoCo lets the links of a joint overlap, except a link whose parent is fixed to the world.
    for joint in spec.joints:
        link = joint.parent
        if link.parent.name != "world":
            spec.add_exclude(bodyname1=link.parent.name, bodyname2=link.name)


def _apply_self_collide(spec: mujoco.MjSpec, urdf_xml: str) -> None:
    """As in SDF, two links collide unless both declare ``self_collide`` false."""
    links = {
        tag.get("reference")
        for tag in ET.fromstring(urdf_xml).iterfind("gazebo[self_collide]")
        # A boolean that goes through a xacro macro comes out as "False".
        if tag.findtext("self_collide").strip().lower() == "false"
    }
    for body in spec.bodies:
        if body.name in links:
            for geom in body.geoms:
                geom.conaffinity = 0


def _ignore_contacts_at_default_pose(
    spec: mujoco.MjSpec, groups: Sequence[ServoGroup]
) -> None:
    """Links that overlap at rest, as a jaw inside its head, would push their servos away."""
    model = spec.compile()
    data = mujoco.MjData(model)
    for group in groups:
        for name, angle in zip(group.joints, group.joint_angles(group.default)):
            data.joint(name).qpos = angle
    mujoco.mj_forward(model, data)
    touching = {
        tuple(sorted(int(model.geom_bodyid[geom]) for geom in contact.geom))
        for contact in data.contact
    }
    for body1, body2 in sorted(touching):
        spec.add_exclude(
            bodyname1=model.body(body1).name, bodyname2=model.body(body2).name
        )


def _add_floor_and_light(spec: mujoco.MjSpec) -> None:
    spec.worldbody.add_geom(
        name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0, 0, 0.05]
    )
    spec.worldbody.add_light(pos=[0, 0, 3], dir=[0, 0, -1])


def _gripper_joints(spec: mujoco.MjSpec, urdf_xml: str) -> set[str]:
    """Return the joints that move beside each ``lucy_tcp``, which sits on the still part."""
    return {
        joint.name
        for tcp in ET.fromstring(urdf_xml).iterfind("lucy_tcp")
        for part in spec.body(tcp.attrib["link"]).parent.bodies
        for joint in part.joints
    }


def stall_and_no_load_amps(actuator_model: str | None) -> tuple[float, float]:
    """Return NaN when no installed driver gives the figures of the servo."""
    figures = actuator_spec(actuator_model) if actuator_model else {}
    return (
        figures.get("stall_current_a", math.nan),
        figures.get("no_load_current_a", math.nan),
    )


def _joint_dynamics(actuator_model: str | None, gain: float) -> dict[str, float]:
    figures = actuator_spec(actuator_model) if actuator_model else {}
    return {
        name: value / abs(gain) ** DYNAMICS_GAIN_POWERS[name]
        for name, value in figures.get("dynamics", {}).items()
    }


def released_dynamics(
    actuator_model: str | None, gain: float
) -> tuple[float, float, float]:
    """
    Return the damping without power, the friction once moving and the speed it starts at.

    The damping is NaN when the servo has no figure of its own without power.
    """
    dynamics = _joint_dynamics(actuator_model, gain)
    return (
        dynamics.get("released_damping", math.nan),
        dynamics.get("moving_friction", 0.0),
        dynamics.get("moving_rad_s", math.inf),
    )


def _add_servo(
    spec: mujoco.MjSpec,
    name: str,
    actuator_model: str | None,
    gain: float,
    is_gripper: bool,
) -> None:
    joint = spec.joint(name)
    figures = actuator_spec(actuator_model) if actuator_model else {}
    if actuator_model and not figures:
        log.warning(
            "joint %s: no installed driver describes %s, using its URDF limits",
            name,
            actuator_model,
        )
    if "stall_torque_nm" in figures:
        max_torque = figures["stall_torque_nm"] / abs(gain)
    else:
        max_torque = joint.actfrcrange[1]  # The effort limit of the URDF.
    if max_torque <= 0:
        raise ValueError(
            f"joint {name}: no actuator model declared and no effort in its URDF"
        )
    joint.actfrcrange = [-max_torque, max_torque]
    servo = spec.add_actuator(
        name=name,
        target=name,
        trntype=mujoco.mjtTrn.mjTRN_JOINT,
        forcelimited=True,
        forcerange=[-max_torque, max_torque],
    )
    if dynamics := _joint_dynamics(actuator_model, gain):
        joint.damping = [dynamics["damping"], 0, 0]
        joint.frictionloss = dynamics["friction"]
        joint.solimp_friction[:2] = FRICTION_IMPEDANCE
        joint.armature = dynamics["armature"]
        is_measured = is_gripper and "measured_stiffness" in dynamics
        source = "measured_" if is_measured else ""
        servo.set_to_position(
            kp=dynamics[f"{source}stiffness"], kv=dynamics[f"{source}velocity_gain"]
        )
    else:
        joint.armature = ARMATURE_KG_M2
        servo.set_to_position(kp=max_torque / FULL_TORQUE_ERROR_RAD, dampratio=1)
