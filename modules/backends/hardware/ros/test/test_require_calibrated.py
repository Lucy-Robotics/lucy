# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_hardware import require_calibrated


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_unreadable_config_is_uncalibrated(tmp_path):
    assert require_calibrated.uncalibrated_actuators(tmp_path / "absent.yaml") == [
        require_calibrated.UNREADABLE_CONFIG
    ]
    garbage = _write(tmp_path / "garbage.yaml", "- just\n- a list\n")
    assert require_calibrated.uncalibrated_actuators(garbage) == [
        require_calibrated.UNREADABLE_CONFIG
    ]


def test_no_actuator_is_calibrated(tmp_path):
    empty = _write(tmp_path / "empty.yaml", "actuators: []\n")
    assert require_calibrated.uncalibrated_actuators(empty) == []


def test_an_uncalibrated_run_folder_is_refused_by_name(tmp_path, capsys):
    _write(tmp_path / "source.yaml", "actuators: [{id: shoulder}]\n")
    assert require_calibrated.main([str(tmp_path)]) == 1
    assert "no physical limits for shoulder" in capsys.readouterr().err


def test_a_calibrated_run_folder_passes(tmp_path):
    _write(
        tmp_path / "source.yaml",
        "actuators: [{offset: 0, limit_min: -1, limit_max: 1, default: 0}]\n",
    )
    assert require_calibrated.main([str(tmp_path)]) == 0


def test_a_run_folder_without_its_source_is_refused(tmp_path, capsys):
    assert require_calibrated.main([str(tmp_path)]) == 1
    error = capsys.readouterr().err
    assert str(tmp_path / "source.yaml") in error
    assert "hardware.urdf@ writes it" in error
