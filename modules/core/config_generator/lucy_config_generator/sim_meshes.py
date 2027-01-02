# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Plain meshes for RViz and Gazebo, downloaded once into ~/.cache/lucy.

The repo ships only meshopt-compressed GLBs, which RViz and gz-sim cannot read.
A robot package lists an archive of its original meshes in
``config/sim_meshes.yaml`` (url, sha256, size). The archive mirrors the
description tree, so its unpacked directory is the xacro ``base_path``.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.error
import urllib.request

import yaml

from .data_dir import lucy_cache_dir
from .data_dir import SIM_MESHES_DIR_ENV

MANIFEST = Path("config") / "sim_meshes.yaml"
DOWNLOAD_TIMEOUT_S = 60


def sim_meshes_root() -> Path:
    chosen = os.environ.get(SIM_MESHES_DIR_ENV, "").strip()
    return Path(chosen).expanduser() if chosen else lucy_cache_dir() / "meshes"


def load_manifest(package_root: Path) -> dict | None:
    path = Path(package_root) / MANIFEST
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(
        data.get(key) for key in ("url", "sha256", "size")
    ):
        raise ValueError(f"{path}: needs url, sha256 and size")
    return data


def _download(url: str, sha256: str, size: int, dest: Path) -> None:
    digest = hashlib.sha256()
    received = 0
    try:
        with (
            urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_S) as src,
            open(dest, "wb") as out,
        ):
            while chunk := src.read(1 << 20):
                received += len(chunk)
                if received > size:
                    break
                digest.update(chunk)
                out.write(chunk)
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(
            f"could not download the simulator meshes from {url}: {e}. "
            "RViz and Gazebo need them once per robot: connect to the internet "
            "and launch again."
        ) from e
    if received != size or digest.hexdigest() != sha256:
        raise RuntimeError(
            f"simulator meshes from {url} do not match config/sim_meshes.yaml "
            f"(got {received} bytes, sha256 {digest.hexdigest()})"
        )


def ensure_sim_meshes(robot_package: str, package_root: Path) -> Path | None:
    """
    Return the base_path holding the robot's plain meshes, downloading them once.

    None when the robot package lists no simulator meshes.
    """
    manifest = load_manifest(package_root)
    if manifest is None:
        return None
    sha256 = str(manifest["sha256"]).lower()
    robot_dir = sim_meshes_root() / robot_package
    target = robot_dir / sha256[:16]
    if target.is_dir():
        return target
    robot_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=robot_dir, prefix=".tmp-"))
    try:
        archive = tmp / "meshes.tar"
        _download(str(manifest["url"]), sha256, int(manifest["size"]), archive)
        unpacked = tmp / "unpacked"
        with tarfile.open(archive) as tar:
            tar.extractall(unpacked, filter="data")
        try:
            os.replace(unpacked, target)
        except OSError:
            if not target.is_dir():
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for old in robot_dir.iterdir():
        if old != target and not old.name.startswith("."):
            shutil.rmtree(old, ignore_errors=True)
    return target


def description_path(candidate: Path, base_path: Path) -> Path:
    """Map a mesh path inside the simulator mesh cache back to the description tree."""
    try:
        rel = Path(candidate).relative_to(sim_meshes_root().resolve())
    except ValueError:
        return candidate
    return Path(base_path).joinpath(*rel.parts[2:]).resolve()
