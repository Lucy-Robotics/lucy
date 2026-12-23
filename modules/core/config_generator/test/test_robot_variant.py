# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.definition import definition_hash
from lucy_config_generator.robot_paths import complete_robot_root
from lucy_config_generator.robot_variant import main
from lucy_config_generator.robot_variant import write_variant
import pytest
import yaml

BASE = {
    "robot_name": "r",
    "actuators": [{"id": "a", "model": "m/1"}, {"id": "b", "model": "m/1"}],
}


@pytest.fixture
def variant(tmp_path, monkeypatch) -> Path:
    share = tmp_path / "install" / "share"
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "install"))
    base = share / "base_urdf"
    for name, text in {
        "config/robot_definition.yaml": yaml.safe_dump(BASE),
        "config/control.launch.yaml": "bridge: host\n",
        "launch/control.launch.py": "base\n",
        "package.xml": "<name>base_urdf</name>",
    }.items():
        (base / name).parent.mkdir(parents=True, exist_ok=True)
        (base / name).write_text(text, encoding="utf-8")
    root = tmp_path / "modules" / "robots" / "variant_urdf"
    (root / "config").mkdir(parents=True)
    (root / "config" / "robot_override.yaml").write_text(
        "extends: base_urdf\nactuators: {'*': {model: m/2}}\n", encoding="utf-8"
    )
    return root


def test_the_variant_gets_the_files_of_the_robot_it_extends(variant, tmp_path):
    output = tmp_path / "out"
    inputs = write_variant(variant, output)
    assert (output / "config/control.launch.yaml").read_text() == "bridge: host\n"
    assert not (output / "package.xml").exists()
    definition = (output / "config/robot_definition.yaml").read_text()
    assert {row["model"] for row in yaml.safe_load(definition)["actuators"]} == {"m/2"}
    assert variant / "config/robot_override.yaml" in inputs
    assert any(path.name == "robot_definition.yaml" for path in inputs)


def test_a_file_of_the_variant_replaces_the_one_it_extends(variant, tmp_path):
    (variant / "launch").mkdir()
    (variant / "launch/control.launch.py").write_text("variant\n", encoding="utf-8")
    write_variant(variant, tmp_path / "out")
    assert (tmp_path / "out/launch/control.launch.py").read_text() == "variant\n"


def test_a_file_removed_from_the_base_leaves_the_variant(variant, tmp_path):
    output = tmp_path / "out"
    write_variant(variant, output)
    (tmp_path / "install/share/base_urdf/config/control.launch.yaml").unlink()
    write_variant(variant, output)
    assert not (output / "config/control.launch.yaml").exists()


def test_presets_of_the_extended_robot_stay_valid_when_only_the_model_differs(
    variant, tmp_path
):
    write_variant(variant, tmp_path / "out")
    text = (tmp_path / "out/config/robot_definition.yaml").read_text()
    assert definition_hash(text) == definition_hash(yaml.safe_dump(BASE))


@pytest.mark.parametrize("text", ["", "actuators: {}\n", "extends: missing_urdf\n"])
def test_a_variant_that_extends_no_installed_robot_fails_the_build(
    variant, tmp_path, capsys, text
):
    (variant / "config/robot_override.yaml").write_text(text, encoding="utf-8")
    assert main([str(variant), str(tmp_path / "out")]) == 1
    assert "robot_override.yaml" in capsys.readouterr().err


def test_a_variant_with_its_own_definition_fails_the_build(variant, tmp_path, capsys):
    (variant / "config/robot_definition.yaml").write_text("robot_name: r\n")
    assert main([str(variant), str(tmp_path / "out")]) == 1
    assert "cannot have its own robot_definition.yaml" in capsys.readouterr().err


def test_the_build_gets_every_input_to_watch(variant, tmp_path, capsys):
    assert main([str(variant), str(tmp_path / "out")]) == 0
    names = {Path(p).name for p in capsys.readouterr().out.split(";")}
    assert {"robot_override.yaml", "robot_definition.yaml"} <= names


def test_a_variant_is_read_from_its_install_and_another_robot_from_its_folder(
    variant, tmp_path
):
    with pytest.raises(LookupError, match="pixi run build"):
        complete_robot_root(variant)
    installed = tmp_path / "install/share/variant_urdf"
    installed.mkdir()
    assert complete_robot_root(variant) == installed
    base = tmp_path / "install/share/base_urdf"
    assert complete_robot_root(base) == base
