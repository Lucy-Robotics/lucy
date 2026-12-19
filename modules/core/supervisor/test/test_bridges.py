# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_control_supervisor.bridges import bridge_processes
from lucy_control_supervisor.bridges import mcu_board_joints

URDF = (
    "<robot>"
    + "".join(
        f'<ros2_control name="n{i}"><hardware><param name="node_name">{n}</param>'
        "</hardware></ros2_control>"
        for i, n in enumerate(("left_arm", "right_arm", "torso_head"))
    )
    + "</robot>"
)


def write(tmp_path, boards, actuators):
    path = tmp_path / "active.yaml"
    lines = ["boards:"]
    for board_id, (serial, with_buses) in boards.items():
        lines.append(f"  {board_id}:")
        lines.append(f"    serial_id: '{serial}'")
        if with_buses:
            lines.append("    buses:")
            lines.append("      - {id: internal, kind: internal_pwm, channels: 18}")
    lines.append("actuators:")
    for board_id, vpin in actuators:
        lines.append(
            f"  - {{id: a{board_id}{vpin}, board: {board_id}, virtual_pin: {vpin}}}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_the_joint_count_is_the_highest_virtual_pin_plus_one(tmp_path):
    path = write(
        tmp_path,
        {"rp2040_torso_head": ("ABC", True), "rp2040_left_arm": ("", False)},
        [("rp2040_torso_head", 0), ("rp2040_torso_head", 22), ("rp2040_left_arm", 0)],
    )
    assert mcu_board_joints(path) == {"torso_head": 23}


def test_a_missing_file_has_no_widths(tmp_path):
    assert mcu_board_joints(tmp_path / "none.yaml") == {}


def test_only_the_board_with_a_serial_starts_and_it_gets_its_width(tmp_path):
    path = write(
        tmp_path,
        {
            "rp2040_left_arm": ("", True),
            "rp2040_right_arm": ("", True),
            "rp2040_torso_head": ("TORSO1", True),
        },
        [
            ("rp2040_left_arm", 0),
            ("rp2040_right_arm", 0),
            ("rp2040_torso_head", 0),
            ("rp2040_torso_head", 22),
        ],
    )
    assert bridge_processes("mcu_bridge", path, URDF) == [
        ("torso_head", ["torso_head", "TORSO1", "--joints=23"])
    ]


def test_a_single_board_without_serial_keeps_an_empty_serial_slot(tmp_path):
    path = write(
        tmp_path, {"rp2040_torso_head": ("", True)}, [("rp2040_torso_head", 1)]
    )
    urdf = URDF.replace("left_arm", "x").replace("right_arm", "y")
    assert bridge_processes("mcu_bridge", path, urdf) == [
        ("torso_head", ["torso_head", "", "--joints=2"])
    ]


def test_boards_without_buses_keep_their_old_arguments(tmp_path):
    path = write(
        tmp_path, {"rp2040_torso_head": ("TORSO1", False)}, [("rp2040_torso_head", 3)]
    )
    assert bridge_processes("mcu_bridge", path, URDF) == [
        ("torso_head", ["torso_head", "TORSO1"])
    ]
