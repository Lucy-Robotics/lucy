"""bridge_exec resolves the argv of one board's bridge from the active hardware config."""

import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest

# bridge_exec imports lucy_config_generator: take it from the source tree so the test
# runs without a colcon install, as workspace-test does.
SOURCES = [
    str(Path(__file__).resolve().parents[1]),
    str(Path(__file__).resolve().parents[4] / "core" / "config_generator"),
]
sys.path[:0] = SOURCES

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


def test_with_packages_the_command_that_compiles_the_firmware_is_given(tmp_path, monkeypatch):
    (tmp_path / ".lucy" / "packages").mkdir(parents=True)
    monkeypatch.setattr(bridge_exec, "__file__", str(tmp_path / "modules/backends/hardware/scripts/bridge_exec.py"))
    with pytest.raises(LookupError, match="lucy add mcu_bridge"):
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
    monkeypatch.setattr(bridge_exec, "run_bridge", lambda *_: pytest.fail("bridge started"))
    assert bridge_exec.main([str(robot), "linux_arm"]) == 1
    assert "unknown/12v" in capsys.readouterr().err


BRIDGE = """
import signal, sys, time
stopped = []
signal.signal(getattr(signal, "SIGBREAK", signal.SIGTERM), lambda *_: stopped.append(1))
print("driving", flush=True)
while not stopped:
    time.sleep(0.05)
time.sleep(0.5)
print("torque released", flush=True)
sys.exit(7)
"""


def test_a_stop_lets_the_bridge_release_the_torque_before_the_unit_exits():
    code = (
        f"import sys; sys.path[:0] = {SOURCES!r}; import bridge_exec; "
        f"sys.exit(bridge_exec.run_bridge([sys.executable, '-c', {BRIDGE!r}]))"
    )
    windows = os.name == "nt"
    unit = subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0,
    )
    try:
        assert unit.stdout.readline().strip() == "driving"
        with pytest.raises(subprocess.TimeoutExpired):
            unit.wait(timeout=0.5)
        unit.send_signal(signal.CTRL_BREAK_EVENT if windows else signal.SIGTERM)
        # The unit's own exit is what makes lucyd kill the rest: by then the bridge is done.
        assert unit.wait(timeout=10) == 7
        assert unit.stdout.read().strip() == "torque released"
    finally:
        unit.kill()


def test_the_firmware_turns_at_the_rate_of_the_controllers(tmp_path, monkeypatch):
    controllers = tmp_path / "controllers.yaml"
    controllers.write_text("controller_manager: {ros__parameters: {update_rate: 60}}\n")
    started = []
    monkeypatch.setenv(bridge_exec.RATE_ENV, "1")
    monkeypatch.setattr(bridge_exec, "declared_bridge", lambda root: "host")
    monkeypatch.setattr(bridge_exec, "bridge_executable", lambda bridge: "host-firmware")
    monkeypatch.setattr(bridge_exec, "hardware_yaml_of", lambda root: tmp_path)
    monkeypatch.setattr(bridge_exec, "require_actuator_drivers", lambda path: None)
    monkeypatch.setattr(bridge_exec, "read_boards", lambda path: {})
    monkeypatch.setattr(
        bridge_exec,
        "run_bridge",
        lambda _: started.append(bridge_exec.os.environ[bridge_exec.RATE_ENV]),
    )
    argv = [str(tmp_path), "linux_so_arm", "--controllers"]
    bridge_exec.main([*argv, str(controllers)])
    assert started == ["60"]
    assert bridge_exec.main([*argv, str(tmp_path / "missing.yaml")]) == 1
    assert started == ["60"]
