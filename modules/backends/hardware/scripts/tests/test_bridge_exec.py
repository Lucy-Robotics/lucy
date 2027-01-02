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

RUN_DIR = Path("run") / "left"


def test_host_bridge_takes_the_node_only():
    boards = {"linux_so_arm": {"serial_id": "S1"}}
    assert bridge_exec.bridge_argv("host", "linux_so_arm", boards, RUN_DIR) == ["so_arm"]


def test_mcu_bridge_takes_the_only_board_without_serial():
    boards = {"rp2040_arm": {}}
    assert bridge_exec.bridge_argv("mcu_bridge", "rp2040_arm", boards, RUN_DIR) == ["arm"]


def test_mcu_bridge_passes_the_serial_of_its_board():
    boards = {"rp2040_arm": {"serial_id": " S1 "}, "rp2040_head": {"serial_id": "S2"}}
    assert bridge_exec.bridge_argv("mcu_bridge", "rp2040_head", boards, RUN_DIR) == ["head", "S2"]


def test_mcu_bridge_refuses_a_board_without_serial_among_several():
    boards = {"rp2040_arm": {"serial_id": "S1"}, "rp2040_head": {}}
    with pytest.raises(ValueError, match="rp2040_head: no serial_id") as refusal:
        bridge_exec.bridge_argv("mcu_bridge", "rp2040_head", boards, RUN_DIR)
    assert str(RUN_DIR / "source.yaml") in str(refusal.value)
    assert "restart hardware.stack@left," in str(refusal.value)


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
    (tmp_path / "source.yaml").write_text(
        "boards: {linux_arm: {}}\nactuators:\n  - {id: a, model: unknown/12v}\n"
    )
    monkeypatch.setattr(bridge_exec, "run_bridge", lambda *_: pytest.fail("bridge started"))
    assert bridge_exec.main([str(robot), "linux_arm", str(tmp_path)]) == 1
    assert "unknown/12v" in capsys.readouterr().err


@pytest.fixture
def mcu_robot(tmp_path, monkeypatch):
    robot = tmp_path / "arms_urdf"
    (robot / "config").mkdir(parents=True)
    (robot / "config" / "control.launch.yaml").write_text("bridge: mcu_bridge\n")
    started = []
    monkeypatch.setattr(bridge_exec, "bridge_executable", lambda _bridge: "mcu")
    monkeypatch.setattr(bridge_exec, "run_bridge", lambda argv: started.append(argv) or 0)
    return robot, started


def test_the_serial_comes_from_the_run_folder(mcu_robot, tmp_path):
    robot, started = mcu_robot
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "source.yaml").write_text(
        "boards: {rp2040_arm: {serial_id: S1}, rp2040_head: {serial_id: S2}}\n"
    )
    assert bridge_exec.main([str(robot), "rp2040_head", str(run_dir)]) == 0
    assert started == [["mcu", "head", "S2"]]


@pytest.mark.parametrize(
    "source, message",
    [
        (None, "source.yaml is missing: hardware.urdf@ writes it"),
        ("[: broken", "source.yaml is unreadable"),
        ("- a list\n", "source.yaml has no boards"),
    ],
)
def test_no_bridge_starts_without_a_readable_config(
    mcu_robot, tmp_path, capsys, source, message
):
    robot, started = mcu_robot
    if source is not None:
        (tmp_path / "source.yaml").write_text(source)
    assert bridge_exec.main([str(robot), "rp2040_head", str(tmp_path)]) == 1
    assert message in capsys.readouterr().err
    assert started == []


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
