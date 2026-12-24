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


def test_the_firmware_turns_at_the_rate_of_the_controllers(tmp_path, monkeypatch):
    controllers = tmp_path / "controllers.yaml"
    controllers.write_text("controller_manager: {ros__parameters: {update_rate: 60}}\n")
    started = []
    monkeypatch.setenv(bridge_exec.RATE_ENV, "1")
    monkeypatch.setattr(bridge_exec, "declared_bridge", lambda root: "host")
    monkeypatch.setattr(bridge_exec, "bridge_executable", lambda bridge: "host-firmware")
    monkeypatch.setattr(bridge_exec, "read_boards", lambda root: {})
    monkeypatch.setattr(
        bridge_exec.os,
        "execvp",
        lambda *_: started.append(bridge_exec.os.environ[bridge_exec.RATE_ENV]),
    )
    argv = [str(tmp_path), "linux_so_arm", "--controllers"]
    bridge_exec.main([*argv, str(controllers)])
    assert started == ["60"]
    assert bridge_exec.main([*argv, str(tmp_path / "missing.yaml")]) == 1
    assert started == ["60"]
