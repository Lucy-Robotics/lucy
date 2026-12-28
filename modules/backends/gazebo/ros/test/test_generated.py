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
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.physical_limits import PHYSICAL_LIMIT_KEYS
from lucy_config_generator.publish import STAMP_FILE
from lucy_config_generator.root_blocks import set_root_block
from lucy_config_generator.testing.imports import reachable_modules
from lucy_gazebo import generated
from lucy_gazebo.generated import ensure_gazebo_files
import pytest
import yaml

_FIXTURES = Path(__file__).resolve().parents[4] / "core/config_generator/test/fixtures"


def _definition() -> str:
    data = yaml.safe_load((_FIXTURES / "test_mapping.yaml").read_text(encoding="utf-8"))
    for actuator in data["actuators"]:
        for key in PHYSICAL_LIMIT_KEYS:
            actuator.pop(key, None)
    return yaml.safe_dump(data, sort_keys=False)


@pytest.fixture
def robot(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    root = tmp_path / "pkg"
    (root / "description" / "urdf").mkdir(parents=True)
    shutil.copy(
        _FIXTURES / "test_robot.urdf.xacro",
        root / "description" / "urdf" / "robot.urdf.xacro",
    )
    (root / "config").mkdir()
    (root / "config" / "robot_definition.yaml").write_text(
        _definition(), encoding="utf-8"
    )
    config_dir = tmp_path / "hardware"
    config_dir.mkdir()
    (config_dir / "active.yaml").write_text(
        set_root_block(seeded_text("pkg", _definition()), "meta", {"name": "default"}),
        encoding="utf-8",
    )
    return config_dir, root


PACKAGES = (Path(ensure.__file__).parent, Path(generated.__file__).parent)


def _core(config_dir: Path, root: Path) -> Path:
    return ensure_generated(config_dir, root).ros2_control_dir


def _gazebo(config_dir: Path, root: Path) -> Path:
    return ensure_gazebo_files(config_dir, root).folder


def _state(folder: Path) -> dict[str, tuple[int, str]]:
    return {
        path.name: (path.stat().st_mtime_ns, path.read_text(encoding="utf-8"))
        for path in folder.iterdir()
        if path.name not in (".lock", "source.yaml")
    }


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
    before = _state(core), _state(simulated)
    with (package / name).open("a", encoding="utf-8") as changed:
        changed.write("\n")
    _core(config_dir, root)
    _gazebo(config_dir, root)
    assert (_state(core) != before[0]) is core_changes
    assert (_state(simulated) != before[1]) is gazebo_changes


def test_a_broken_gazebo_template_leaves_the_core_files_working(robot, package):
    config_dir, root = robot
    core = _core(config_dir, root)
    before = _state(core)
    template = package / "lucy_gazebo" / "templates" / "gazebo.xacro.j2"
    template.write_text("{% broken %}", encoding="utf-8")
    with pytest.raises(Exception, match="broken"):
        _gazebo(config_dir, root)
    assert not (backend_dir_for(config_dir, "gazebo") / STAMP_FILE).exists()
    assert ensure_generated(config_dir, root).ros2_control_xacro.is_file()
    assert _state(core) == before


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
