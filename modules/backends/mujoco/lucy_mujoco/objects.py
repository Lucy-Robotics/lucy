# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Iterator
import itertools
from pathlib import Path
import xml.etree.ElementTree as ET

from lucy_mujoco.mesh_files import read_triangles
import mujoco
import numpy as np

FIRM_CONTACT_IMPEDANCE = 0.995
SHORTEST_CONTACT_TIME_STEPS = 2
FRICTION_TO_NORMAL_IMPEDANCE = 10
NOSLIP_ITERATIONS = 5
FLOOR_FRICTION = 0.4
# The viewer of MuJoCo hides this group until its key, 3, is pressed.
COLLISION_GROUP = 3
HIDDEN_GROUP = 5
PLANE_THICKNESS_M = 1e-6
RED = (0.8, 0.05, 0.22, 1)
UNTOUCHABLE = {"contype": 0, "conaffinity": 0}


def add_objects(spec: mujoco.MjSpec, urdf_xml: str) -> None:
    for tag in ET.fromstring(urdf_xml).iterfind("lucy_object"):
        _hold_without_slip(spec.option)
        body = spec.worldbody.add_body(
            name=tag.attrib["name"], pos=_numbers(tag, "xyz")
        )
        if "rpy" in tag.attrib:
            mujoco.mju_euler2Quat(body.quat, _numbers(tag, "rpy"), "XYZ")
        body.add_freejoint()
        size = np.array(_numbers(tag, "size"))
        box = body.add_geom(
            type=mujoco.mjtGeom.mjGEOM_BOX,
            size=size / 2,
            mass=float(tag.attrib["mass"]),
            rgba=RED,
        )
        solids = [box]
        if mesh := tag.get("mesh"):
            solids = _shape_as_mesh(spec, body, box, mesh, size)
        floor = spec.geom("floor")
        for solid in [*solids, floor]:
            solid.priority = 1
            solid.solref[0] = SHORTEST_CONTACT_TIME_STEPS * spec.option.timestep
            solid.solimp[:2] = FIRM_CONTACT_IMPEDANCE
        floor.priority = 2
        floor.friction[0] = FLOOR_FRICTION


def _hold_without_slip(option: mujoco.MjOption) -> None:
    """Without all three, a held object creeps out of the gripper, or drifts sideways."""
    option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC
    option.impratio = FRICTION_TO_NORMAL_IMPEDANCE
    option.noslip_iterations = NOSLIP_ITERATIONS


def _shape_as_mesh(
    spec: mujoco.MjSpec,
    body: mujoco.MjsBody,
    box: mujoco.MjsGeom,
    uri: str,
    size: np.ndarray,
) -> list[mujoco.MjsGeom]:
    """Draw the mesh in place of the box, at its size, and return the solids that touch."""
    path = uri.removeprefix("file://")
    triangles = read_triangles(Path(path))
    lowest, highest = triangles.min(axis=(0, 1)), triangles.max(axis=(0, 1))
    scale = size / (highest - lowest)
    center = scale * (lowest + highest) / 2
    spec.add_mesh(name=uri, file=path, scale=scale)
    solids = []
    for octant, points in enumerate(_octants(triangles * scale - center)):
        name = f"{uri} {octant}"
        spec.add_mesh(name=name, uservert=points.ravel())
        solids.append(
            body.add_geom(
                type=mujoco.mjtGeom.mjGEOM_MESH,
                meshname=name,
                mass=0,
                group=COLLISION_GROUP,
            )
        )
    body.add_geom(
        type=mujoco.mjtGeom.mjGEOM_MESH,
        meshname=uri,
        pos=-center,
        mass=box.mass,
        rgba=RED,
        **UNTOUCHABLE,
    )
    box.mass = box.contype = box.conaffinity = 0
    box.group = HIDDEN_GROUP
    return solids


def _octants(triangles: np.ndarray) -> Iterator[np.ndarray]:
    """
    Yield the points of the eight parts that the middle planes cut.

    MuJoCo takes the convex hull of each, so tunnels that cross at the center stay open.
    """
    points = [triangles.reshape(-1, 3)]
    ends = np.roll(triangles, 1, axis=1)
    for axis in range(3):
        before, after = triangles[..., axis], ends[..., axis]
        cut = before * after < 0
        share = (before[cut] / (before[cut] - after[cut]))[:, None]
        points.append(triangles[cut] + share * (ends[cut] - triangles[cut]))
    points = np.concatenate(points)
    for signs in itertools.product((-1, 1), repeat=3):
        yield points[(points * signs > -PLANE_THICKNESS_M).all(axis=1)]


def _numbers(tag: ET.Element, attribute: str) -> list[float]:
    return [float(number) for number in tag.attrib[attribute].split()]
