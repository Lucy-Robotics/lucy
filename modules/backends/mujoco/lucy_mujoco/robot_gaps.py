# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Container
from pathlib import Path
import xml.etree.ElementTree as ET

MESH_FORMATS = (".stl", ".obj", ".dae")


def fill_gaps(urdf_xml: str, driven_joints: Container[str]) -> tuple[str, list[str]]:
    """Return a URDF that MuJoCo loads, and what the robot does not declare."""
    # MuJoCo opens mesh paths, not URIs.
    robot = ET.fromstring(urdf_xml.replace("file://", ""))
    lost_meshes, untouchable, weightless = [], [], []
    for link in robot.iterfind("link"):
        lost_meshes += _remove_unreadable_shapes(link)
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
        "links without a collision shape, they touch nothing": untouchable,
        "links without a mass, guessed from their shape": weightless,
        "joints without a motor in the robot definition, they move freely": idle,
    }
    return ET.tostring(robot, encoding="unicode"), [
        f"{gap}: {', '.join(names)}" for gap, names in gaps.items() if names
    ]


def _remove_unreadable_shapes(link: ET.Element) -> list[str]:
    """Return the meshes left out."""
    lost = []
    for shape in link.findall("collision") + link.findall("visual"):
        mesh = shape.find("geometry/mesh")
        if mesh is not None and not _is_readable(Path(mesh.get("filename"))):
            link.remove(shape)
            lost.append(mesh.get("filename"))
    return lost


def _is_readable(mesh: Path) -> bool:
    return mesh.suffix.lower() in MESH_FORMATS and mesh.is_file()
