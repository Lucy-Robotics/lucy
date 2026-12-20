# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import require_calibrated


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


def test_main_fails_and_names_the_missing_actuators(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        require_calibrated,
        "hardware_yaml_of",
        lambda _pkg: _write(tmp_path / "source.yaml", "actuators: [{}]\n"),
    )
    monkeypatch.setattr(
        require_calibrated, "uncalibrated_actuators", lambda _p: ["shoulder"]
    )
    assert require_calibrated.main([str(tmp_path / "robot")]) == 1
    assert "shoulder" in capsys.readouterr().err


def test_main_succeeds_when_calibrated(tmp_path, monkeypatch):
    monkeypatch.setattr(require_calibrated, "hardware_yaml_of", lambda _pkg: tmp_path)
    monkeypatch.setattr(require_calibrated, "uncalibrated_actuators", lambda _p: [])
    assert require_calibrated.main([str(tmp_path / "robot")]) == 0
