import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ci_core_bringup_test as bringup  # noqa: E402


def _urdf(*paths):
    meshes = "".join(f'<link name="l{i}"><visual><geometry><mesh filename="file://{p}"/>'
                     f"</geometry></visual></link>" for i, p in enumerate(paths))
    return f'<robot name="r">{meshes}</robot>'


def test_a_mesh_with_only_its_glb_beside_resolves(tmp_path, monkeypatch):
    monkeypatch.setattr(bringup, "ROOT", tmp_path)
    (tmp_path / "meshes" / "full").mkdir(parents=True)
    (tmp_path / "meshes" / "full" / "arm.stl.glb").write_bytes(b"glb")
    bringup.check_meshes_resolve_locally(_urdf(tmp_path / "meshes" / "arm.stl"))


def test_a_mesh_with_neither_original_nor_glb_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(bringup, "ROOT", tmp_path)
    with pytest.raises(bringup.CheckFailed, match="do not exist"):
        bringup.check_meshes_resolve_locally(_urdf(tmp_path / "meshes" / "arm.stl"))
