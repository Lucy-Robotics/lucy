# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil

from lucy_config_generator import control_files
from lucy_config_generator import stamp as stamping
from lucy_config_generator.data_dir import backend_dir_for
from lucy_config_generator.definition import generation_source
from lucy_config_generator.publish import STAMP_FILE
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


PACKAGES = (Path(control_files.__file__).parent, Path(generated.__file__).parent)


def _gazebo(config_dir: Path, root: Path) -> Path:
    source_text = generation_source(config_dir, root, root.name)
    return ensure_gazebo_files(source_text, config_dir, root).folder


@pytest.fixture
def package(monkeypatch, tmp_path) -> Path:
    copies = tmp_path / "copy"
    for source in PACKAGES:
        shutil.copytree(
            source, copies / source.name, ignore=shutil.ignore_patterns("__pycache__")
        )
    core = copies / "lucy_config_generator"
    monkeypatch.setattr(stamping, "__file__", str(core / "stamp.py"))
    monkeypatch.setattr(generated, "_PACKAGE_DIR", copies / "lucy_gazebo")
    return copies


@pytest.mark.parametrize(
    "name",
    [
        "lucy_gazebo/generated.py",
        "lucy_gazebo/templates/gazebo.xacro.j2",
        "lucy_gazebo/templates/gazebo_bridge.yaml.j2",
        "lucy_config_generator/publish.py",
        "lucy_config_generator/templates/ros2_control_joint.xacro.j2",
        "lucy_config_generator/templates/controllers.yaml.j2",
        "lucy_config_generator/generate.py",
        "lucy_config_generator/uncalibrated.py",
    ],
)
def test_a_changed_generator_file_renders_again(robot, package, name):
    config_dir, root = robot
    folder = _gazebo(config_dir, root)
    before = folder_state(folder)
    with (package / name).open("a", encoding="utf-8") as changed:
        changed.write("\n")
    _gazebo(config_dir, root)
    assert folder_state(folder) != before


def test_a_broken_template_leaves_no_valid_stamp(robot, package):
    config_dir, root = robot
    template = package / "lucy_gazebo" / "templates" / "gazebo.xacro.j2"
    template.write_text("{% broken %}", encoding="utf-8")
    with pytest.raises(Exception, match="broken"):
        _gazebo(config_dir, root)
    assert not (backend_dir_for(config_dir, "gazebo") / STAMP_FILE).exists()
