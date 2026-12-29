# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil

from lucy_config_generator import ensure
from lucy_config_generator import stamp as stamping
from lucy_config_generator.data_dir import backend_dir_for
from lucy_config_generator.data_dir import generated_dir_for
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.publish import STAMP_FILE
from lucy_config_generator.testing.imports import reachable_modules
from lucy_config_generator.testing.robot_package import folder_state
from lucy_config_generator.testing.robot_package import write_robot_package
from lucy_gazebo import generated
from lucy_gazebo.generated import ensure_gazebo_files
import pytest

_FIXTURES = Path(__file__).resolve().parents[4] / "core/config_generator/test/fixtures"


@pytest.fixture
def robot(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    return write_robot_package(tmp_path, _FIXTURES)


PACKAGES = (Path(ensure.__file__).parent, Path(generated.__file__).parent)


def _core(config_dir: Path, root: Path) -> Path:
    return ensure_generated(config_dir, root).ros2_control_dir


def _gazebo(config_dir: Path, root: Path) -> Path:
    return ensure_gazebo_files(config_dir, root).folder


@pytest.fixture
def package(monkeypatch, tmp_path) -> Path:
    copies = tmp_path / "copy"
    for source in PACKAGES:
        shutil.copytree(
            source, copies / source.name, ignore=shutil.ignore_patterns("__pycache__")
        )
    core = copies / "lucy_config_generator"
    for module in (ensure, stamping):
        monkeypatch.setattr(module, "__file__", str(core / Path(module.__file__).name))
    monkeypatch.setattr(generated, "_PACKAGE_DIR", copies / "lucy_gazebo")
    return copies


def test_each_provider_writes_only_its_own_folder(robot):
    config_dir, root = robot
    core = generated_dir_for(config_dir)
    simulated = backend_dir_for(config_dir, "gazebo")
    assert _gazebo(config_dir, root) == simulated
    assert not core.exists()
    shutil.rmtree(simulated)
    assert _core(config_dir, root) == core
    assert not simulated.exists()
    assert not list(core.glob("gazebo*"))


@pytest.mark.parametrize(
    "name, core_changes, gazebo_changes",
    [
        ("lucy_gazebo/generated.py", False, True),
        ("lucy_gazebo/templates/gazebo.xacro.j2", False, True),
        ("lucy_gazebo/templates/gazebo_bridge.yaml.j2", False, True),
        ("lucy_config_generator/ensure.py", True, False),
        ("lucy_config_generator/templates/ros2_control.xacro.j2", True, False),
        ("lucy_config_generator/templates/ros2_control_joint.xacro.j2", True, True),
        ("lucy_config_generator/templates/controllers.yaml.j2", True, True),
        ("lucy_config_generator/generate.py", True, True),
        ("lucy_config_generator/uncalibrated.py", True, True),
        ("lucy_config_generator/templates/config_bus_servo_board.rs.j2", False, False),
    ],
)
def test_a_changed_input_renders_only_the_providers_that_use_it(
    robot, package, name, core_changes, gazebo_changes
):
    config_dir, root = robot
    core, simulated = _core(config_dir, root), _gazebo(config_dir, root)
    before = folder_state(core), folder_state(simulated)
    with (package / name).open("a", encoding="utf-8") as changed:
        changed.write("\n")
    _core(config_dir, root)
    _gazebo(config_dir, root)
    assert (folder_state(core) != before[0]) is core_changes
    assert (folder_state(simulated) != before[1]) is gazebo_changes


def test_a_broken_gazebo_template_leaves_the_core_files_working(robot, package):
    config_dir, root = robot
    core = _core(config_dir, root)
    before = folder_state(core)
    template = package / "lucy_gazebo" / "templates" / "gazebo.xacro.j2"
    template.write_text("{% broken %}", encoding="utf-8")
    with pytest.raises(Exception, match="broken"):
        _gazebo(config_dir, root)
    assert not (backend_dir_for(config_dir, "gazebo") / STAMP_FILE).exists()
    assert ensure_generated(config_dir, root).ros2_control_xacro.is_file()
    assert folder_state(core) == before


def test_the_stamp_covers_every_module_the_renderer_imports():
    plumbing = {
        "data_dir.py",
        "definition.py",
        "file_lock.py",
        "generated_files.py",
        "publish.py",
        "root_blocks.py",
        "stamp.py",
    }
    used = reachable_modules(Path(generated.__file__))
    assert used - plumbing <= set(stamping.SHARED_FILES)
