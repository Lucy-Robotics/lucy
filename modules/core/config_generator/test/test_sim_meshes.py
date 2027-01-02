# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import tarfile

from lucy_config_generator import sim_meshes
import pytest
import yaml

MESH = "robot_description/meshes/stl/part.stl"
ROBOTS = Path(__file__).resolve().parents[3] / "robots"


def _archive(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def _package(tmp_path: Path, archive: Path, **override) -> Path:
    root = tmp_path / "pkg"
    (root / "config").mkdir(parents=True, exist_ok=True)
    data = archive.read_bytes()
    manifest = {
        "url": archive.as_uri(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        **override,
    }
    (root / "config/sim_meshes.yaml").write_text(yaml.safe_dump(manifest))
    return root


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))


def test_downloads_once_and_maps_back(tmp_path):
    archive = _archive(tmp_path / "m.tar.gz", {MESH: b"solid"})
    root = _package(tmp_path, archive)

    base = sim_meshes.ensure_sim_meshes("robot", root)
    assert (base / MESH).read_bytes() == b"solid"
    archive.unlink()
    assert sim_meshes.ensure_sim_meshes("robot", root) == base

    description = tmp_path / "description"
    assert sim_meshes.description_path((base / MESH).resolve(), description) == (
        (description / MESH).resolve()
    )
    outside = tmp_path / "other.stl"
    assert sim_meshes.description_path(outside, description) == outside


def test_new_archive_replaces_the_old_one(tmp_path):
    first = sim_meshes.ensure_sim_meshes(
        "robot", _package(tmp_path, _archive(tmp_path / "a.tar.gz", {MESH: b"a"}))
    )
    second = sim_meshes.ensure_sim_meshes(
        "robot", _package(tmp_path, _archive(tmp_path / "b.tar.gz", {MESH: b"b"}))
    )
    assert second != first and not first.exists()
    assert (second / MESH).read_bytes() == b"b"


def test_rejects_a_mismatched_archive(tmp_path):
    archive = _archive(tmp_path / "m.tar.gz", {MESH: b"solid"})
    root = _package(tmp_path, archive, sha256="0" * 64)
    with pytest.raises(RuntimeError, match="do not match"):
        sim_meshes.ensure_sim_meshes("robot", root)
    assert not list((sim_meshes.sim_meshes_root() / "robot").iterdir())


def test_offline_error_names_the_url(tmp_path):
    archive = _archive(tmp_path / "m.tar.gz", {MESH: b"solid"})
    root = _package(tmp_path, archive)
    archive.unlink()
    with pytest.raises(RuntimeError, match="connect to the internet"):
        sim_meshes.ensure_sim_meshes("robot", root)


def test_refuses_paths_outside_the_cache(tmp_path):
    archive = _archive(tmp_path / "m.tar.gz", {"../escape.stl": b"x"})
    with pytest.raises(tarfile.OutsideDestinationError):
        sim_meshes.ensure_sim_meshes("robot", _package(tmp_path, archive))
    assert not (sim_meshes.sim_meshes_root() / "robot/escape.stl").exists()


def test_no_manifest_means_no_simulator_meshes(tmp_path):
    assert sim_meshes.ensure_sim_meshes("robot", tmp_path) is None


@pytest.mark.parametrize("robot", ["so_arm101_urdf", "inmoov_urdf", "inmoov_i2_urdf"])
def test_robot_manifests_are_complete(robot):
    manifest = sim_meshes.load_manifest(ROBOTS / robot)
    assert manifest["url"].startswith("https://")
    assert len(manifest["sha256"]) == 64
