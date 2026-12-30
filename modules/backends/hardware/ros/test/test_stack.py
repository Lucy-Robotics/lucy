# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import shutil

from lucy_config_generator import rendering
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.errors import CalibrationError
from lucy_hardware import generated
from lucy_hardware import stack
import pytest
import yaml

SO_ARM101 = Path(__file__).resolve().parents[4] / "robots" / "so_arm101_urdf"


@pytest.fixture(autouse=True)
def user_folders(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))


def _config(edit=lambda data: None) -> str:
    definition = SO_ARM101 / "config" / "robot_definition.yaml"
    text = seeded_text(SO_ARM101.name, definition.read_text(encoding="utf-8"))
    data = yaml.safe_load(text)
    edit(data)
    return yaml.safe_dump(data, sort_keys=False)


def _calibrate(data):
    data["calibration"] = {"homing_offsets": {}}
    for actuator in data["actuators"]:
        actuator.update(offset=0.0, limit_min=-0.1, limit_max=0.1, default=0.0)


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def _files(folder):
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def _run(run_dir, *options):
    return stack.main([str(SO_ARM101), str(run_dir), *map(str, options)])


def _given_configuration(tmp_path):
    active = tmp_path / "config"
    active.mkdir()
    _write(active / "active.yaml", _config())
    given = _config(lambda data: data["controller_manager"].update(update_rate=37))
    return _write(tmp_path / "given.yaml", given)


def test_a_given_configuration_replaces_the_active_one(tmp_path):
    given = _given_configuration(tmp_path)
    assert _run(tmp_path / "run") == 0
    assert b"update_rate: 37" not in _files(tmp_path / "run")["controllers.yaml"]
    assert _run(tmp_path / "run", "--config", given) == 0
    files = _files(tmp_path / "run")
    assert b"update_rate: 37" in files["controllers.yaml"]
    assert files["source.yaml"] == given.read_bytes()


def test_an_invalid_configuration_keeps_the_previous_run_folder(tmp_path, capsys):
    assert _run(tmp_path / "run") == 0
    before = _files(tmp_path / "run")
    broken = _config(lambda data: data["actuators"][0].update(board="nowhere"))
    given = _write(tmp_path / "given.yaml", broken)
    assert _run(tmp_path / "run", "--config", given) == 1
    assert "nowhere" in capsys.readouterr().err
    assert _files(tmp_path / "run") == before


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
    _write(package / "templates" / shared.name, text)
    monkeypatch.setattr(generated, "_PACKAGE_DIR", package)


def test_calibrated_limits_are_accepted(tmp_path):
    given = _write(tmp_path / "given.yaml", _config(_calibrate))
    assert _run(tmp_path / "run", "--config", given) == 0


def test_a_wrong_generated_limit_stops_the_stack(wrong_limits, tmp_path, capsys):
    given = _write(tmp_path / "given.yaml", _config(_calibrate))
    for _cache in ("cold", "warm"):
        assert _run(tmp_path / "run", "--config", given) == 1
        error = capsys.readouterr().err
        assert "generated limits do not match the calibration" in error
        assert "limit_max is 9, expected 0.1" in error
        assert not (tmp_path / "run").exists()


def test_no_caller_gets_files_with_a_wrong_limit(wrong_limits, tmp_path):
    source = _config(_calibrate)
    with pytest.raises(CalibrationError, match="limit_max is 9, expected 0.1"):
        generated.ensure_hardware_files(source, tmp_path / "config", SO_ARM101)


def test_a_cache_rendered_meanwhile_is_not_taken_for_a_wrong_limit(
    wrong_limits, tmp_path, monkeypatch, capsys
):
    render = generated.ensure_control_files

    def ensure(*args, **options):
        files = render(*args, **options)
        _write(files.folder / ".stamp", "another configuration")
        return files

    monkeypatch.setattr(generated, "ensure_control_files", ensure)
    given = _write(tmp_path / "given.yaml", _config(_calibrate))
    assert _run(tmp_path / "run", "--config", given) == 1
    error = capsys.readouterr().err
    assert "run the command again" in error
    assert "do not match" not in error


def test_an_uncalibrated_robot_has_no_limit_to_check(wrong_limits, tmp_path):
    given = _write(tmp_path / "given.yaml", _config())
    assert _run(tmp_path / "run", "--config", given) == 0
