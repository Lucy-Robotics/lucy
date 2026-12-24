# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import backend_stack
from lucy_config_generator.generated_files import GeneratedFiles
import pytest


@pytest.fixture
def generated(monkeypatch, tmp_path):
    gen_dir = tmp_path / "generated"
    gen_dir.mkdir()
    (gen_dir / "controllers.yaml").write_text(
        "controller_manager: {}\n", encoding="utf-8"
    )
    files = GeneratedFiles(
        gen_dir, "ros2_control.xacro", gen_dir / "controllers.yaml", None
    )
    monkeypatch.setattr(backend_stack, "resolve_config_dir", lambda package: tmp_path)
    monkeypatch.setattr(backend_stack, "ensure_generated", lambda *args: files)
    written: list[tuple[str, Path]] = []

    def write_robot_urdf(robot_root, backend, inputs, output):
        written.append((backend, output))
        output.write_text("<robot/>", encoding="utf-8")

    monkeypatch.setattr(backend_stack, "write_robot_urdf", write_robot_urdf)
    return written


def test_writes_the_urdf_and_the_controllers_into_the_run_folder(generated, tmp_path):
    run_dir = tmp_path / "run" / "so_arm101_urdf"
    backend_stack.main(
        [str(tmp_path / "so_arm101_urdf"), str(run_dir), "--backend", "emulator"]
    )
    assert generated == [("emulator", run_dir / "robot.urdf")]
    assert (run_dir / "controllers.yaml").read_text(encoding="utf-8") == (
        "controller_manager: {}\n"
    )


def test_fast_keeps_the_full_rate_of_the_robot(generated, monkeypatch, tmp_path):
    rates = []
    monkeypatch.setattr(backend_stack, "normal_rate_hz", lambda root: 60)
    monkeypatch.setattr(
        backend_stack, "write_controllers", lambda src, dst, rate: rates.append(rate)
    )
    run_dir = tmp_path / "run"
    argv = [str(tmp_path / "so_arm101_urdf"), str(run_dir), "--backend", "hardware"]
    backend_stack.main(argv)
    (run_dir / "fast").touch()
    backend_stack.main(argv)
    assert rates == [60, None]


def test_refuses_an_unknown_backend(generated, tmp_path):
    with pytest.raises(SystemExit):
        backend_stack.main([str(tmp_path), str(tmp_path / "run"), "--backend", "mock"])
    assert generated == []
