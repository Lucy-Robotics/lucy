import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ci_graph_checks  # noqa: E402
from ci_stack import CheckFailed  # noqa: E402


def _urdf(*paths):
    meshes = "".join(f'<link name="l{i}"><visual><geometry><mesh filename="{p}"/>'
                     f"</geometry></visual></link>" for i, p in enumerate(paths))
    return f'<robot name="r">{meshes}</robot>'


def test_a_mesh_with_only_its_glb_beside_resolves(tmp_path, monkeypatch):
    monkeypatch.setattr(ci_graph_checks, "ROOT", tmp_path)
    (tmp_path / "meshes" / "full").mkdir(parents=True)
    (tmp_path / "meshes" / "full" / "arm.stl.glb").write_bytes(b"glb")
    ci_graph_checks.check_meshes_resolve_locally(_urdf(tmp_path / "meshes" / "arm.stl"))


def test_a_mesh_with_neither_original_nor_glb_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(ci_graph_checks, "ROOT", tmp_path)
    with pytest.raises(CheckFailed, match="does not exist"):
        ci_graph_checks.check_meshes_resolve_locally(_urdf(tmp_path / "meshes" / "arm.stl"))


def test_a_mesh_of_another_folder_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(ci_graph_checks, "ROOT", tmp_path / "lucy")
    (tmp_path / "arm.stl").write_bytes(b"stl")
    with pytest.raises(CheckFailed, match="outside"):
        ci_graph_checks.check_meshes_resolve_locally(_urdf(tmp_path / "arm.stl"))


@pytest.mark.parametrize("uri", ["file:///D:/lucy/my%20arm.stl", "file://D:/lucy/my%20arm.stl"])
def test_a_windows_file_uri_keeps_its_drive(uri):
    assert str(ci_graph_checks.mesh_path(uri)).replace("\\", "/") == "D:/lucy/my arm.stl"
