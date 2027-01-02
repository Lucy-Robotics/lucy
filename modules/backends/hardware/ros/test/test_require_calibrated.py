# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_hardware import require_calibrated


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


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
