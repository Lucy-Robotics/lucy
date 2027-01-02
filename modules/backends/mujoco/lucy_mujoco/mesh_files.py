# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
from typing import Any

from lucy_mujoco.collada import read_collada
import mujoco
import numpy as np

MESH_FORMATS = (".stl", ".obj", ".dae")
FLATNESS = 1e-4
FLAT_PART_THICKNESS_M = 0.001


def read_mesh(path: Path) -> dict[str, Any]:
    """Return the fields of a MjsMesh that load the file, or raise a ValueError that names it."""
    is_collada = path.suffix.lower() == ".dae"
    points, faces = read_collada(path) if is_collada else _read_with_mujoco(path)
    second_side = _second_side(points)
    if not is_collada and not len(second_side):
        return {"file": str(path)}  # Keeps the normals of the file.
    return {
        "file": "",
        "uservert": np.concatenate([points, second_side]).ravel(),
        "userface": faces.ravel(),
    }


def read_triangles(path: Path) -> np.ndarray:
    points, faces = _read_with_mujoco(path)
    return points[faces]


def _read_with_mujoco(path: Path) -> tuple[np.ndarray, np.ndarray]:
    spec = mujoco.MjSpec()
    # A shell may be flat.
    shell = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
    spec.add_mesh(name=path.stem, file=str(path), inertia=shell)
    try:
        model = spec.compile()
    except ValueError as error:
        raise ValueError(f"{path}: {str(error).splitlines()[0]}") from error
    # MuJoCo moves the points to the center and the main axes of the mesh.
    rotation = np.empty(9)
    mujoco.mju_quat2Mat(rotation, model.mesh_quat[0])
    points = model.mesh_vert @ rotation.reshape(3, 3).T + model.mesh_pos[0]
    return points, model.mesh_face


def _second_side(points: np.ndarray) -> np.ndarray:
    """Return the points a flat part, such as a screen, lacks to have a convex hull."""
    _, spans, axes = np.linalg.svd(points - points.mean(axis=0), full_matrices=False)
    if spans[2] > spans[0] * FLATNESS:
        return np.empty((0, 3))
    return points + axes[2] * FLAT_PART_THICKNESS_M
