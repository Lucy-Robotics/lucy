# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from functools import partial
from pathlib import Path
import shutil

from lucy_config_generator import rendering
from lucy_config_generator.errors import CalibrationError
from lucy_config_generator.testing.control_backend import calibrate
from lucy_config_generator.testing.control_backend import ControlBackendTests
from lucy_config_generator.testing.control_backend import robot_config
from lucy_config_generator.testing.control_backend import run_stack
from lucy_config_generator.testing.control_backend import write_text
from lucy_hardware import generated
from lucy_hardware import stack
import pytest

REPOSITORY = Path(__file__).resolve().parents[5]
SO_ARM101 = REPOSITORY / "modules" / "robots" / "so_arm101_urdf"
_config = partial(robot_config, SO_ARM101)
_run = partial(run_stack, stack.main, SO_ARM101)


class TestStack(ControlBackendTests):
    backend = "hardware"
    main = staticmethod(stack.main)
    repository = REPOSITORY
    robot_root = SO_ARM101
    references = Path(__file__).resolve().parent / "references"


@pytest.fixture
def wrong_limits(tmp_path, monkeypatch):
    package = tmp_path / "lucy_hardware"
    shutil.copytree(Path(generated.__file__).parent, package)
    shared = Path(rendering.__file__).parent / "templates" / "ros2_control.xacro.j2"
    text = shared.read_text(encoding="utf-8")
    wrong = (
        "{{ control_joint(joint) | replace('\"limit_max\">0.1', '\"limit_max\">9') }}"
    )
    assert "{{ control_joint(joint) }}" in text
    text = text.replace("{{ control_joint(joint) }}", wrong)
    write_text(package / "templates" / shared.name, text)
    monkeypatch.setattr(generated, "_PACKAGE_DIR", package)


def test_calibrated_limits_are_accepted(tmp_path):
    given = write_text(tmp_path / "given.yaml", _config(calibrate))
    assert _run(tmp_path / "run", "--config", given) == 0


def test_a_wrong_generated_limit_stops_the_stack(wrong_limits, tmp_path, capsys):
    given = write_text(tmp_path / "given.yaml", _config(calibrate))
    for _cache in ("cold", "warm"):
        assert _run(tmp_path / "run", "--config", given) == 1
        error = capsys.readouterr().err
        assert "generated limits do not match the calibration" in error
        assert "limit_max is 9, expected 0.1" in error
        assert not (tmp_path / "run").exists()


def test_no_caller_gets_files_with_a_wrong_limit(wrong_limits, tmp_path):
    source = _config(calibrate)
    with pytest.raises(CalibrationError, match="limit_max is 9, expected 0.1"):
        generated.ensure_hardware_files(source, tmp_path / "config", SO_ARM101)


def test_a_cache_rendered_meanwhile_is_not_taken_for_a_wrong_limit(
    wrong_limits, tmp_path, monkeypatch, capsys
):
    render = generated.ensure_control_files

    def ensure(*args, **options):
        files = render(*args, **options)
        write_text(files.folder / ".stamp", "another configuration")
        return files

    monkeypatch.setattr(generated, "ensure_control_files", ensure)
    given = write_text(tmp_path / "given.yaml", _config(calibrate))
    assert _run(tmp_path / "run", "--config", given) == 1
    error = capsys.readouterr().err
    assert "run the command again" in error
    assert "do not match" not in error


def test_an_uncalibrated_robot_has_no_limit_to_check(wrong_limits, tmp_path):
    given = write_text(tmp_path / "given.yaml", _config())
    assert _run(tmp_path / "run", "--config", given) == 0
