"""bridge_exec resolves the argv of one board's bridge from the active hardware config."""

from pathlib import Path
import sys

import pytest

# bridge_exec imports lucy_config_generator: take it from the source tree so the test
# runs without a colcon install, as workspace-test does.
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "core" / "config_generator"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bridge_exec  # noqa: E402


def test_host_bridge_takes_the_node_only():
    boards = {"linux_so_arm": {"serial_id": "S1"}}
    assert bridge_exec.bridge_argv("host", "linux_so_arm", boards) == ["so_arm"]


def test_mcu_bridge_takes_the_only_board_without_serial():
    boards = {"rp2040_arm": {}}
    assert bridge_exec.bridge_argv("mcu_bridge", "rp2040_arm", boards) == ["arm"]


def test_mcu_bridge_passes_the_serial_of_its_board():
    boards = {"rp2040_arm": {"serial_id": " S1 "}, "rp2040_head": {"serial_id": "S2"}}
    assert bridge_exec.bridge_argv("mcu_bridge", "rp2040_head", boards) == ["head", "S2"]


def test_mcu_bridge_refuses_a_board_without_serial_among_several():
    boards = {"rp2040_arm": {"serial_id": "S1"}, "rp2040_head": {}}
    with pytest.raises(ValueError, match="rp2040_head"):
        bridge_exec.bridge_argv("mcu_bridge", "rp2040_head", boards)


def test_executable_is_looked_up_in_the_ament_prefixes(tmp_path):
    exe = tmp_path / "lib" / "lucy_host" / "host-firmware"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    assert bridge_exec.bridge_executable("host", [str(tmp_path)]) == str(exe)
    with pytest.raises(LookupError, match="lucy_mcu_bridge"):
        bridge_exec.bridge_executable("mcu_bridge", [str(tmp_path)])


def test_robot_with_an_unknown_bridge_is_refused(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "control.launch.yaml").write_text("bridge: usb\n")
    with pytest.raises(ValueError, match="usb"):
        bridge_exec.declared_bridge(tmp_path)


def test_no_bridge_starts_for_a_servo_without_driver(tmp_path, monkeypatch, capsys):
    robot = tmp_path / "arm_urdf"
    (robot / "config").mkdir(parents=True)
    (robot / "config" / "control.launch.yaml").write_text("bridge: host\n")
    hardware_yaml = tmp_path / "source.yaml"
    hardware_yaml.write_text("actuators:\n  - {id: a, model: unknown/12v}\n")
    monkeypatch.setattr(bridge_exec, "hardware_yaml_of", lambda _root: hardware_yaml)
    monkeypatch.setattr(bridge_exec.os, "execvp", lambda *_: pytest.fail("bridge started"))
    assert bridge_exec.main([str(robot), "linux_arm"]) == 1
    assert "unknown/12v" in capsys.readouterr().err
