# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator import hardware_bridge
import pytest

URDF = """<robot>
<ros2_control name="a"><hardware><param name="node_name">arm</param></hardware></ros2_control>
<ros2_control name="b"><hardware><param name="node_name">wrist</param></hardware></ros2_control>
</robot>"""


def test_host_bridge_runs_once_per_ros2_control_node():
    assert hardware_bridge.bridge_processes("host", {}, URDF) == [
        ("arm", ["arm"]),
        ("wrist", ["wrist"]),
    ]


def test_mcu_bridge_takes_the_only_board_without_serial():
    hw = {"boards": {"rp2040_arm": {}}}
    assert hardware_bridge.bridge_processes("mcu_bridge", hw, URDF) == [
        ("arm", ["arm"])
    ]


def test_mcu_bridge_leaves_out_boards_without_serial_when_several():
    hw = {"boards": {"rp2040_arm": {"serial_id": "S1"}, "mega_wrist": {}}}
    assert hardware_bridge.bridge_processes("mcu_bridge", hw, URDF) == [
        ("arm", ["arm", "S1"])
    ]


def test_unknown_bridge_is_refused():
    with pytest.raises(ValueError):
        hardware_bridge.bridge_processes("usb", {}, URDF)


def test_executable_is_found_in_the_ament_prefixes(tmp_path):
    exe = tmp_path / "lib" / "lucy_host" / "host-firmware"
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    assert hardware_bridge.bridge_executable("host", [str(tmp_path)]) == str(exe)
    with pytest.raises(LookupError):
        hardware_bridge.bridge_executable("mcu_bridge", [str(tmp_path)])


def test_uncalibrated_actuators_read_the_hardware_yaml(tmp_path):
    path = tmp_path / "source.yaml"
    path.write_text("actuators: [{id: a, enabled: true}]\n", encoding="utf-8")
    assert hardware_bridge.uncalibrated_actuators(path)
    assert hardware_bridge.uncalibrated_actuators(tmp_path / "none.yaml") == [
        hardware_bridge.UNREADABLE_CONFIG
    ]
