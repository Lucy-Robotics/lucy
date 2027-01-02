# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import shutil

from lucy_config_generator import rendering
from lucy_config_generator.data_dir import backend_dir_for
from lucy_config_generator.publish import STAMP_FILE
from lucy_hardware import generated
from lucy_hardware import stack
import pytest

SO_ARM101 = Path(__file__).resolve().parents[4] / "robots" / "so_arm101_urdf"


@pytest.fixture
def stacks(tmp_path, monkeypatch):
    emulator = pytest.importorskip("lucy_emulator.stack")
    gazebo = pytest.importorskip("lucy_gazebo.stack")
    monkeypatch.setattr(gazebo, "ensure_sim_meshes", lambda *_args: None)
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    return {"emulator": emulator, "gazebo": gazebo, "hardware": stack}


def _run(module, run_dir):
    return module.main([str(SO_ARM101), str(run_dir)])


def _stamp(tmp_path, backend):
    path = backend_dir_for(tmp_path / "config", backend) / STAMP_FILE
    return path.stat().st_mtime_ns, path.read_text(encoding="utf-8")


def test_a_broken_hardware_template_leaves_the_other_backends_working(
    stacks, tmp_path, monkeypatch, capsys
):
    for name, module in stacks.items():
        assert _run(module, tmp_path / name) == 0
    others = ("emulator", "gazebo")
    before = [_stamp(tmp_path, name) for name in others]
    package = tmp_path / "lucy_hardware"
    shutil.copytree(Path(generated.__file__).parent, package)
    (package / "templates" / "hardware.xacro.j2").write_text("{% broken %}", "utf-8")
    monkeypatch.setattr(generated, "_PACKAGE_DIR", package)
    assert _run(stack, tmp_path / "hardware") == 1
    assert "broken" in capsys.readouterr().err
    for name in others:
        assert _run(stacks[name], tmp_path / "again" / name) == 0
    assert [_stamp(tmp_path, name) for name in others] == before


@pytest.mark.parametrize("backend", ["emulator", "gazebo", "hardware"])
def test_a_backend_writes_only_its_own_cache(stacks, tmp_path, backend):
    assert _run(stacks[backend], tmp_path / "run") == 0
    caches = backend_dir_for(tmp_path / "config", backend).parent
    assert [path.name for path in caches.iterdir()] == [backend]


@pytest.mark.parametrize("backend", ["emulator", "gazebo", "hardware"])
def test_only_mujoco_changes_how_long_a_silent_firmware_is_trusted(
    stacks, tmp_path, backend
):
    assert _run(stacks[backend], tmp_path / "run") == 0
    urdf = (tmp_path / "run" / "robot.urdf").read_text("utf-8")
    assert "heartbeat_timeout_ms" not in urdf


@pytest.mark.parametrize("backend", ["emulator", "hardware"])
def test_the_control_backends_render_the_shared_template(
    stacks, tmp_path, monkeypatch, backend
):
    shared = tmp_path / "templates"
    shutil.copytree(rendering._SHARED_TEMPLATES, shared)
    template = shared / "ros2_control.xacro.j2"
    text = template.read_text(encoding="utf-8")
    assert "  </ros2_control>" in text
    template.write_text(
        text.replace("  </ros2_control>", "    <shared/>\n  </ros2_control>"), "utf-8"
    )
    monkeypatch.setattr(rendering, "_SHARED_TEMPLATES", shared)
    assert _run(stacks[backend], tmp_path / "run") == 0
    assert "<shared/>" in (tmp_path / "run" / "robot.urdf").read_text("utf-8")
