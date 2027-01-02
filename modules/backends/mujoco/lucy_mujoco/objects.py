# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from lucy_mujoco.mesh_files import mesh_points
import mujoco

FIRM_CONTACT_IMPEDANCE = 0.995
SHORTEST_CONTACT_TIME_STEPS = 2
FRICTION_TO_NORMAL_IMPEDANCE = 10
NOSLIP_ITERATIONS = 5
# The viewer of MuJoCo hides this group until its key, 3, is pressed.
COLLISION_GROUP = 3
RED = (0.8, 0.1, 0.1, 1)


def add_objects(spec: mujoco.MjSpec, urdf_xml: str) -> None:
    for tag in ET.fromstring(urdf_xml).iterfind("lucy_object"):
        _hold_without_slip(spec.option)
        body = spec.worldbody.add_body(
            name=tag.attrib["name"], pos=_numbers(tag, "xyz")
        )
        body.add_freejoint()
        box = body.add_geom(
            type=mujoco.mjtGeom.mjGEOM_BOX,
            size=[side / 2 for side in _numbers(tag, "size")],
            mass=float(tag.attrib["mass"]),
            rgba=RED,
            priority=1,
        )
        box.solref[0] = SHORTEST_CONTACT_TIME_STEPS * spec.option.timestep
        box.solimp[:2] = FIRM_CONTACT_IMPEDANCE
        if mesh := tag.get("mesh"):
            box.group = COLLISION_GROUP
            _draw(spec, body, mesh, _numbers(tag, "size"))


def _hold_without_slip(option: mujoco.MjOption) -> None:
    """Without all three, a held object creeps out of the gripper, or drifts sideways."""
    option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC
    option.impratio = FRICTION_TO_NORMAL_IMPEDANCE
    option.noslip_iterations = NOSLIP_ITERATIONS


def _draw(
    spec: mujoco.MjSpec, body: mujoco.MjsBody, uri: str, size: list[float]
) -> None:
    """Draw the mesh at the size of the box that stands for it in the contacts."""
    path = uri.removeprefix("file://")
    points = mesh_points(Path(path))
    lowest, highest = points.min(axis=0), points.max(axis=0)
    scale = size / (highest - lowest)
    spec.add_mesh(name=uri, file=path, scale=scale)
    body.add_geom(
        type=mujoco.mjtGeom.mjGEOM_MESH,
        meshname=uri,
        pos=-scale * (lowest + highest) / 2,
        mass=0,
        contype=0,
        conaffinity=0,
        rgba=RED,
    )


def _numbers(tag: ET.Element, attribute: str) -> list[float]:
    return [float(number) for number in tag.attrib[attribute].split()]
