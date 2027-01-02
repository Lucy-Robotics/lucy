# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import xml.etree.ElementTree as ET

from lucy_config_generator import backend_stack
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.generated_files import GeneratedFiles
import pytest
import yaml

SO_ARM101 = Path(__file__).resolve().parents[3] / "robots" / "so_arm101_urdf"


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

    def write_robot_urdf(robot_root, backend, inputs, output, meshes):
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


@pytest.mark.parametrize("use_sim_time", [False, True])
def test_robot_state_publisher_reads_the_urdf_of_the_run_folder(tmp_path, use_sim_time):
    backend_stack.write_rsp_params(tmp_path, use_sim_time=use_sim_time)
    text = (tmp_path / backend_stack.RSP_YAML).read_text(encoding="utf-8")
    params = yaml.safe_load(text)["robot_state_publisher"]["ros__parameters"]
    assert params["use_sim_time"] is use_sim_time


@pytest.mark.parametrize("backend", ["mock", "gazebo"])
def test_refuses_a_backend_it_does_not_build(generated, tmp_path, backend):
    with pytest.raises(SystemExit):
        backend_stack.main([str(tmp_path), str(tmp_path / "run"), "--backend", backend])
    assert generated == []


def test_calibrated_limits_reach_the_emulator_urdf(tmp_path, monkeypatch):
    definition = SO_ARM101 / "config" / "robot_definition.yaml"
    text = seeded_text(SO_ARM101.name, definition.read_text(encoding="utf-8"))
    data = yaml.safe_load(text)
    data["calibration"] = {"homing_offsets": {}}
    for actuator in data["actuators"]:
        actuator.update(offset=0.0, limit_min=-0.1, limit_max=0.1, default=0.0)
    (tmp_path / "active.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    backend_stack.write_backend_stack(SO_ARM101, "emulator", tmp_path / "run")
    urdf = ET.parse(tmp_path / "run" / "robot.urdf").getroot()
    limits = [
        (float(param.text), name)
        for interface in urdf.findall("./ros2_control/joint/command_interface")
        for name in ("min", "max")
        for param in interface.findall(f"param[@name='{name}']")
    ]
    assert sorted(limits) == [(-0.1, "min")] * 6 + [(0.1, "max")] * 6
