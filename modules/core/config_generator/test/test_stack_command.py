# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import shutil
import subprocess

import jinja2
from lucy_config_generator.stack_command import run_stack_command
from lucy_config_generator.stack_command import StackRequest
import pytest
import yaml

MAPPING = Path(__file__).resolve().parent / "fixtures" / "test_mapping.yaml"


@pytest.fixture
def robot_root(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path / "hardware"))
    root = tmp_path / "arm_urdf"
    (root / "config").mkdir(parents=True)
    shutil.copy(MAPPING, root / "config" / "robot_definition.yaml")
    return root


@pytest.fixture
def requests() -> list[StackRequest]:
    return []


@pytest.fixture
def run(robot_root, requests, tmp_path):
    def run(*options, write_stack=requests.append):
        argv = [str(robot_root), str(tmp_path / "run"), *map(str, options)]
        return run_stack_command("Write files.", write_stack, argv)

    return run


def test_the_active_configuration_is_the_default(run, requests, robot_root, tmp_path):
    assert run() == 0
    [request] = requests
    assert request.robot_root == robot_root
    assert request.run_dir == tmp_path / "run"
    assert request.config_dir == tmp_path / "hardware"
    assert yaml.safe_load(request.source_text)["definition"]["package"] == "arm_urdf"


def test_a_configuration_without_an_update_rate_is_refused(
    run, requests, tmp_path, capsys
):
    data = yaml.safe_load(MAPPING.read_text(encoding="utf-8"))
    data["controller_manager"] = {}
    config = tmp_path / "candidate.yaml"
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert run("--config", config) == 1
    assert capsys.readouterr().err.startswith("error: controller_manager.update_rate")
    assert requests == []


def test_a_given_configuration_is_used_word_for_word(run, requests, tmp_path):
    text = "# mine\n" + MAPPING.read_text(encoding="utf-8")
    config = tmp_path / "candidate.yaml"
    config.write_text(text, encoding="utf-8")
    assert run("--config", config) == 0
    assert requests[0].source_text == text


@pytest.mark.parametrize(
    "text, message",
    [
        (None, "candidate.yaml"),
        ("[: broken", "while parsing"),
        ("- a list\n", "the YAML root must be a mapping"),
        ("robot_name: arm\n", "missing"),
        ("actuators: [5]\ncalibration: {}\n", "homing_offsets"),
    ],
)
def test_an_invalid_configuration_is_refused(
    run, requests, tmp_path, capsys, text, message
):
    config = tmp_path / "candidate.yaml"
    if text is not None:
        config.write_text(text, encoding="utf-8")
    assert run("--config", config) == 1
    error = capsys.readouterr().err
    assert error.startswith("error: ")
    assert message in error
    assert requests == []


@pytest.mark.parametrize(
    "error",
    [
        jinja2.TemplateError("it broke"),
        OSError("it broke"),
        RuntimeError("it broke"),
        subprocess.SubprocessError("it broke"),
        ValueError("it broke"),
        yaml.YAMLError("it broke"),
    ],
    ids=lambda error: type(error).__name__,
)
def test_a_failed_stack_is_one_readable_line(run, capsys, error):
    def fail(_request):
        raise error

    assert run(write_stack=fail) == 1
    assert capsys.readouterr().err == "error: it broke\n"
