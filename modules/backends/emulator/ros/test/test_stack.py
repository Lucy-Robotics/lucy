# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from lucy_config_generator.definition import seeded_text
from lucy_emulator import stack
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


def test_calibrated_limits_reach_the_emulator_urdf(tmp_path):
    given = _write(tmp_path / "given.yaml", _config(_calibrate))
    assert _run(tmp_path / "run", "--config", given) == 0
    urdf = ET.parse(tmp_path / "run" / "robot.urdf").getroot()
    limits = [
        (float(param.text), name)
        for interface in urdf.findall("./ros2_control/joint/command_interface")
        for name in ("min", "max")
        for param in interface.findall(f"param[@name='{name}']")
    ]
    assert sorted(limits) == [(-0.1, "min")] * 6 + [(0.1, "max")] * 6


def test_the_emulator_runs_without_the_hardware_module(tmp_path):
    code = (
        "import sys; sys.modules['lucy_hardware'] = None; "
        "from lucy_emulator.stack import main; sys.exit(main(sys.argv[1:]))"
    )
    command = [sys.executable, "-c", code, str(SO_ARM101), str(tmp_path / "run")]
    subprocess.run(command, check=True)
    assert "EmulatorSystem" in (tmp_path / "run" / "robot.urdf").read_text("utf-8")
