# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Container
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

from lucy_mujoco.mesh_files import MESH_FORMATS
from lucy_mujoco.mesh_files import read_mesh


def fill_gaps(
    urdf_xml: str, driven_joints: Container[str]
) -> tuple[str, list[str], dict[str, dict[str, Any]]]:
    """
    Return a URDF that MuJoCo loads, what the robot does not declare, and its meshes.

    The URDF names each mesh by its key in the last value, which read_mesh() gives.
    """
    # MuJoCo opens mesh paths, not URIs.
    robot = ET.fromstring(urdf_xml.replace("file://", ""))
    meshes, lost_meshes, refused_meshes = _name_meshes(robot)
    untouchable, weightless = [], []
    for link in robot.iterfind("link"):
        _remove_shapes_without_mesh(link, meshes)
        has_collision = link.find("collision") is not None
        if not has_collision and link.find("visual") is None:
            continue  # A frame, which lacks nothing.
        if not has_collision:
            untouchable.append(link.get("name"))
        if link.find("inertial/mass") is None:
            weightless.append(link.get("name"))
    idle = [
        joint.get("name")
        for joint in robot.iterfind("joint")
        if joint.get("type") != "fixed"
        and joint.find("mimic") is None
        and joint.get("name") not in driven_joints
    ]
    gaps = {
        "meshes left out, not found as STL, OBJ or DAE files "
        "(config/sim_meshes.yaml of the robot lists them)": lost_meshes,
        "meshes left out, not readable": refused_meshes,
        "links without a collision shape, they touch nothing": untouchable,
        "links without a mass, guessed from their shape": weightless,
        "joints without a motor in the robot definition, they move freely": idle,
    }
    named_gaps = [f"{gap}: {', '.join(names)}" for gap, names in gaps.items() if names]
    return ET.tostring(robot, encoding="unicode"), named_gaps, meshes


def _name_meshes(
    robot: ET.Element,
) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
    """Return the meshes by their new name, the files not found and why others are refused."""
    uses = {}
    for mesh in robot.iterfind("link/*/geometry/mesh"):
        uses.setdefault(mesh.get("filename"), []).append(mesh)
    meshes, lost, refused = {}, [], []
    for number, (filename, users) in enumerate(uses.items()):
        path = Path(filename)
        if path.suffix.lower() not in MESH_FORMATS or not path.is_file():
            lost.append(filename)
            continue
        # MuJoCo takes two files of the same name, in two folders, for one mesh.
        name = f"{number}_{path.name}"
        try:
            meshes[name] = read_mesh(path)
        except ValueError as error:
            refused.append(str(error))
            continue
        for mesh in users:
            mesh.set("filename", name)
    return meshes, lost, refused


def _remove_shapes_without_mesh(link: ET.Element, meshes: Container[str]) -> None:
    for shape in link.findall("collision") + link.findall("visual"):
        mesh = shape.find("geometry/mesh")
        if mesh is not None and mesh.get("filename") not in meshes:
            link.remove(shape)
