# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import actuators
from lucy_control_supervisor import bridge_launch
from lucy_control_supervisor import bridge_process
from lucy_control_supervisor.stack_config import _StackConfig
from lucy_control_supervisor.stack_steps import StackRunner
import pytest
from runner_fakes import FakePopen
from runner_fakes import RecordingLogger


def config(config_dir):
    return _StackConfig(
        urdf_path=Path("robot.urdf"),
        base_path=Path("base"),
        controllers_yaml=Path("controllers.yaml"),
        use_mock_hardware=False,
        ros2_control_file="r.xacro",
        config_dir=config_dir,
    )


@pytest.fixture
def started(monkeypatch, tmp_path):
    launched = []

    def popen(argv, **kwargs):
        launched.append((argv, kwargs))
        return FakePopen(code=0)

    monkeypatch.setenv("LUCY_BRIDGE", "mcu_bridge")
    monkeypatch.setattr(
        bridge_launch,
        "bridge_processes",
        lambda bridge, yaml_path, urdf: [("left", ["--board", "left"])],
    )
    monkeypatch.setattr(bridge_launch, "bridge_executable", lambda b: "/bin/mcu")
    r = StackRunner(RecordingLogger(), popen=popen)
    r.TERMINATE_TIMEOUT_S = 0.0
    return r, launched, tmp_path


def test_bridge_runs_once_per_board_and_is_tracked(started):
    r, launched, tmp_path = started
    r.start_bridges(config(tmp_path), "<robot/>")
    assert [argv for argv, _ in launched] == [["/bin/mcu", "--board", "left"]]
    assert bridge_process.popen_kwargs().items() <= launched[0][1].items()
    assert [(c.name, c.kind) for c in r.children] == [("mcu_bridge_left", "bridge")]


def test_no_bridge_named_starts_nothing(started, monkeypatch):
    r, launched, tmp_path = started
    monkeypatch.delenv("LUCY_BRIDGE")
    r.start_bridges(config(tmp_path), "<robot/>")
    assert launched == []
    assert "LUCY_BRIDGE is unset" in r._logger.at("warning")[0]


def test_bridge_without_a_config_dir_is_refused(started):
    r, launched, _ = started
    r.start_bridges(config(None), "<robot/>")
    assert launched == []
    assert "no hardware config directory" in r._logger.at("error")[0]


def test_invalid_hardware_config_is_reported(started, monkeypatch):
    r, launched, tmp_path = started

    def invalid(*args):
        raise ValueError("board left has no serial_id")

    monkeypatch.setattr(bridge_launch, "bridge_processes", invalid)
    r.start_bridges(config(tmp_path), "<robot/>")
    assert launched == []
    assert r._logger.at("error") == ["LUCY_BRIDGE: board left has no serial_id"]


@pytest.mark.parametrize("bridge, hint", [("mcu_bridge", True), ("host", False)])
def test_nothing_to_drive_warns_with_a_board_hint_for_mcu(
    started, monkeypatch, bridge, hint
):
    r, launched, tmp_path = started
    monkeypatch.setenv("LUCY_BRIDGE", bridge)
    monkeypatch.setattr(bridge_launch, "bridge_processes", lambda *a: [])
    r.start_bridges(config(tmp_path), "<robot/>")
    assert launched == []
    warning = r._logger.at("warning")[0]
    assert warning.startswith(f"{bridge}: nothing to drive")
    assert ("serial_id" in warning) is hint


def test_unbuilt_bridge_package_is_reported(started, monkeypatch):
    r, launched, tmp_path = started

    def missing(bridge):
        raise LookupError("mcu_bridge is not built")

    monkeypatch.setattr(bridge_launch, "bridge_executable", missing)
    r.start_bridges(config(tmp_path), "<robot/>")
    assert launched == []
    assert r._logger.at("error") == ["mcu_bridge is not built"]


def test_bridges_run_by_lucyd_are_not_started_again(started, monkeypatch):
    r, launched, tmp_path = started
    monkeypatch.setenv(bridge_launch.BRIDGES_EXTERNAL_ENV, "1")
    r.start_bridges(config(tmp_path), "<robot/>")
    assert launched == []
    assert r.children == []


def test_the_host_bridge_gets_the_values_of_its_servos(started, monkeypatch):
    r, launched, tmp_path = started
    driver = tmp_path / actuators.INDEX / "lucy_feetech"
    driver.parent.mkdir(parents=True)
    driver.write_text(
        "sts3215: {variants: {7v4_345: {stall_torque_nm: 1.91, stall_current_a: 2.5, "
        "no_load_current_a: 0.15, current_lsb_a: 0.0065}}}",
        encoding="utf-8",
    )
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path))
    monkeypatch.setattr(actuators, "catalogue", actuators.catalogue.__wrapped__)
    monkeypatch.setenv("LUCY_BRIDGE", "host")
    monkeypatch.setattr(
        bridge_launch, "bridge_processes", lambda *a: [("so_arm", ["so_arm"])]
    )
    (tmp_path / "active.yaml").write_text(
        "actuators:\n"
        "  - {board: linux_so_arm, physical_pin: 1, model: sts3215/7v4_345}\n",
        encoding="utf-8",
    )
    r.start_bridges(config(tmp_path), "<robot/>")
    assert [argv[1:] for argv, _ in launched] == [
        [
            "so_arm",
            "servo=1,stall_torque_nm=1.91,stall_current_a=2.5,"
            "no_load_current_a=0.15,current_lsb_a=0.0065",
        ]
    ]
