# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

NS = {"c": "http://www.collada.org/2005/11/COLLADASchema"}
# shortcut: what Blender does not write, until a robot has some.
UNREAD = (
    *("polylist", "polygons", "tristrips", "trifans", "instance_node"),
    *("translate", "rotate", "scale", "skew", "lookat"),
)
EXPORT_AS = "export it as triangles placed by a <matrix>"


def read_collada(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """
    Return the points in meters and the triangles of a .dae file, which MuJoCo cannot read.

    Raise a ValueError that names the file if it cannot be read.
    """
    try:
        return _read(ET.parse(path).getroot())
    except (ET.ParseError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error
    except (AttributeError, LookupError, StopIteration, TypeError) as error:
        # An element, an attribute or a reference is missing.
        raise ValueError(f"{path}: not valid COLLADA, {error!r}") from error


def _read(root: ET.Element) -> tuple[np.ndarray, np.ndarray]:
    unit = root.find("c:asset/c:unit", NS)
    meters = float(unit.get("meter", 1)) if unit is not None else 1.0
    meshes = {
        f"#{geometry.get('id')}": _triangles(geometry)
        for geometry in root.iterfind(".//c:geometry", NS)
    }
    for tag in UNREAD:
        if root.find(f".//c:{tag}", NS) is not None:
            raise ValueError(f"<{tag}> is not read, {EXPORT_AS}")
    corners = []
    for scene in root.iterfind(".//c:visual_scene", NS):
        _place(scene, np.eye(4), meshes, corners)
    if not sum(map(len, corners)):
        raise ValueError(f"no triangle, {EXPORT_AS}")
    points, faces = np.unique(np.concatenate(corners), axis=0, return_inverse=True)
    return points * meters, faces.reshape(-1, 3)


def _numbers(text: str, kind: type) -> np.ndarray:
    return np.array(text.split(), dtype=kind)


def _triangles(geometry: ET.Element) -> np.ndarray:
    """Return the three corners of each triangle, one after the other."""
    corners = [np.empty((0, 3))]
    for triangles in geometry.iterfind("c:mesh/c:triangles", NS):
        indices = _numbers(triangles.findtext("c:p", "", NS), int)
        if not len(indices):
            continue
        inputs = triangles.findall("c:input", NS)
        vertex = next(i for i in inputs if i.get("semantic") == "VERTEX")
        vertices = geometry.find(f".//c:vertices[@id='{vertex.get('source')[1:]}']", NS)
        position = vertices.find("c:input[@semantic='POSITION']", NS).get("source")[1:]
        source = geometry.find(f".//c:source[@id='{position}']/c:float_array", NS)
        step = 1 + max(int(i.get("offset")) for i in inputs)
        used = indices[int(vertex.get("offset")) :: step]
        corners.append(_numbers(source.text, float).reshape(-1, 3)[used])
    return np.concatenate(corners)


def _place(
    parent: ET.Element,
    pose: np.ndarray,
    meshes: dict[str, np.ndarray],
    corners: list[np.ndarray],
) -> None:
    for node in parent.iterfind("c:node", NS):
        matrix = node.find("c:matrix", NS)
        placed = pose if matrix is None else pose @ _numbers(matrix.text, float).reshape(4, 4)
        for instance in node.iterfind("c:instance_geometry", NS):
            points = meshes[instance.get("url")]
            corners.append(points @ placed[:3, :3].T + placed[:3, 3])
        _place(node, placed, meshes, corners)
