# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.data_dir import definition_file
from lucy_config_generator.definition import definition_hash
from lucy_config_generator.definition import DEFINITION_KEY
from lucy_config_generator.definition import generation_source
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.definition import with_actuator_models_of
from lucy_config_generator.root_blocks import read_root_block
import pytest
import yaml

DEFINITION = """\
# wiring
robot: r
actuators:
  - id: a
    urdf_joint: A
"""
ACTUATOR_MODEL = "    model: m/1\n"


def package_root(tmp_path: Path, text: str = DEFINITION) -> Path:
    root = tmp_path / "package"
    (root / "config").mkdir(parents=True, exist_ok=True)
    definition_file(root).write_text(text, encoding="utf-8")
    return root


def test_comments_alone_do_not_change_the_definition():
    assert definition_hash(DEFINITION) == definition_hash("robot: r\n" + DEFINITION)
    assert definition_hash(DEFINITION) != definition_hash(DEFINITION.replace("A", "B"))


def test_declaring_an_actuator_model_does_not_change_the_definition():
    assert definition_hash(DEFINITION + ACTUATOR_MODEL) == definition_hash(DEFINITION)


def test_the_models_come_from_the_definition_and_nothing_else_does():
    calibrated = DEFINITION + "    offset: 0.5\n    model: old/one\n"
    (actuator,) = yaml.safe_load(
        with_actuator_models_of(DEFINITION + ACTUATOR_MODEL, calibrated)
    )["actuators"]
    assert actuator == {"id": "a", "urdf_joint": "A", "offset": 0.5, "model": "m/1"}


@pytest.mark.parametrize("text", ["a: [", "", "- 1\n", DEFINITION + ACTUATOR_MODEL])
def test_a_text_without_a_model_to_change_stays_as_it_is(text):
    assert with_actuator_models_of(DEFINITION + ACTUATOR_MODEL, text) == text


def test_the_source_has_the_models_active_yaml_lacks(tmp_path):
    root = package_root(tmp_path, DEFINITION + ACTUATOR_MODEL)
    config_dir = tmp_path / "hardware"
    config_dir.mkdir()
    (config_dir / "active.yaml").write_text(
        seeded_text("r", DEFINITION + "    offset: 0.5\n").replace(
            definition_hash(DEFINITION + "    offset: 0.5\n"),
            definition_hash(DEFINITION),
        ),
        encoding="utf-8",
    )
    (actuator,) = yaml.safe_load(generation_source(config_dir, root, "r"))["actuators"]
    assert (actuator["offset"], actuator["model"]) == (0.5, "m/1")


def test_seeded_text_stamps_the_package_and_the_hash():
    text = seeded_text("r", DEFINITION)
    assert text.startswith(DEFINITION)
    assert read_root_block(text, DEFINITION_KEY) == {
        "package": "r",
        "hash": definition_hash(DEFINITION),
    }


def test_the_source_is_the_stamped_definition_without_an_active_yaml(tmp_path):
    root = package_root(tmp_path)
    source = generation_source(tmp_path / "hardware", root, "r")
    assert source == seeded_text("r", DEFINITION)
    assert not (tmp_path / "hardware").exists()


def test_the_source_is_active_yaml_while_the_definition_holds(tmp_path):
    root = package_root(tmp_path)
    config_dir = tmp_path / "hardware"
    config_dir.mkdir()
    edited = seeded_text("r", DEFINITION) + "calibration:\n  a: 1\n"
    (config_dir / "active.yaml").write_text(edited, encoding="utf-8")
    assert generation_source(config_dir, root, "r") == edited


def test_the_source_is_the_definition_when_active_yaml_is_stale(tmp_path):
    root = package_root(tmp_path, DEFINITION + "  - id: b\n    urdf_joint: B\n")
    config_dir = tmp_path / "hardware"
    config_dir.mkdir()
    stale = seeded_text("r", DEFINITION)
    (config_dir / "active.yaml").write_text(stale, encoding="utf-8")
    source = generation_source(config_dir, root, "r")
    assert "urdf_joint: B" in source
    assert (config_dir / "active.yaml").read_text(encoding="utf-8") == stale


def test_the_source_is_active_yaml_without_a_definition(tmp_path):
    config_dir = tmp_path / "hardware"
    config_dir.mkdir()
    (config_dir / "active.yaml").write_text(DEFINITION, encoding="utf-8")
    assert generation_source(config_dir, tmp_path / "empty_pkg", "r") == DEFINITION


def test_no_definition_nor_active_yaml_says_why(tmp_path):
    with pytest.raises(FileNotFoundError, match="robot_definition.yaml"):
        generation_source(tmp_path / "hardware", tmp_path / "empty_pkg", "r")
