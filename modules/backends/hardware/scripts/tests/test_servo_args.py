# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import sys

import pytest

sys.path[:0] = [
    str(Path(__file__).resolve().parents[1]),
    str(Path(__file__).resolve().parents[4] / "core" / "config_generator"),
]

import bridge_exec  # noqa: E402
from lucy_config_generator import actuators  # noqa: E402

FEETECH = Path(__file__).resolve().parents[4] / "drivers" / "control_chain" / "feetech" / "actuators.yaml"
SOURCE = """
boards: {linux_arm: {}, rp2040_hand: {serial_id: S}}
actuators:
  - {id: a, board: linux_arm, physical_pin: 1, model: sts3215/12v_345}
  - {id: b, board: linux_arm, physical_pin: 2, model: sts3215/7v4_345}
  - {id: c, board: rp2040_hand, physical_pin: 3, model: sts3215/7v4_345}
  - {id: d, board: linux_arm, physical_pin: 4}
"""


@pytest.fixture
def start(tmp_path, monkeypatch):
    def run(bridge: str, drivers: str = FEETECH.read_text(encoding="utf-8")):
        index = tmp_path / actuators.INDEX / "lucy_feetech"
        index.parent.mkdir(parents=True)
        index.write_text(drivers, encoding="utf-8")
        actuators.catalogue.cache_clear()
        robot = tmp_path / "arm_urdf"
        (robot / "config").mkdir(parents=True)
        (robot / "config" / "control.launch.yaml").write_text(f"bridge: {bridge}\n")
        source = tmp_path / "source.yaml"
        source.write_text(SOURCE)
        monkeypatch.setattr(bridge_exec, "hardware_yaml_of", lambda _root: source)
        board = {"host": "linux_arm", "mcu_bridge": "rp2040_hand"}[bridge]
        return bridge_exec.main([str(robot), board]), started

    started = []
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path))
    monkeypatch.setattr(bridge_exec, "bridge_executable", lambda bridge: bridge)
    monkeypatch.setattr(bridge_exec, "run_bridge", lambda argv: started.append(argv) or 0)
    yield run
    actuators.catalogue.cache_clear()


def test_the_host_bridge_gets_the_values_of_each_servo_of_its_board(start):
    assert start("host") == (
        0,
        [
            [
                "host",
                "arm",
                "servo=1,stall_torque_nm=2.94,stall_current_a=2.7,no_load_current_a=0.18,current_lsb_a=0.0065",
                "servo=2,stall_torque_nm=1.91,stall_current_a=2.5,no_load_current_a=0.15,current_lsb_a=0.0065",
            ]
        ],
    )


def test_the_board_bridge_gets_no_servo_values(start):
    assert start("mcu_bridge") == (0, [["mcu_bridge", "hand", "S"]])


def test_the_bridge_does_not_start_when_the_driver_lacks_a_value(start, capsys):
    drivers = "sts3215: {variants: {12v_345: {stall_torque_nm: 2.9}, 7v4_345: {min_volts: 4.5}}}"
    assert start("host", drivers) == (1, [])
    assert "stall_current_a" in capsys.readouterr().err
