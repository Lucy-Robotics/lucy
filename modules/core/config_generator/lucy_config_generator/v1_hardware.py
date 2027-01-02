# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .controller_names import TORQUE_ENABLE_INTERFACE
from .ros2_control import CommandInterface
from .ros2_control import Controller
from .ros2_control import ControlSystem
from .ros2_control import Joint
from .schema import BOARD_CLASS_BUS_SERVO_ONLY
from .schema import derive_ros2_hardware_name
from .schema import derive_ros2_node_name


@dataclass(frozen=True)
class JointLayout:

    params: tuple[str, ...]
    command_interfaces: tuple[str, ...]
    state_interfaces: tuple[str, ...]
    position_limits: bool


def board_ids_in_yaml_order(data: dict[str, Any]) -> list[str]:
    """Preserve ``boards:`` key order from YAML (PyYAML + Python 3.7+ dict order)."""
    boards = data["boards"]
    if not isinstance(boards, dict):
        raise ValueError("boards must be a mapping")
    return list(boards.keys())


def actuators_for_board(
    data: dict[str, Any], board_id: str, *, enabled_only: bool
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for a in data["actuators"]:
        if a["board"] != board_id:
            continue
        if enabled_only and not a.get("enabled", True):
            continue
        out.append(a)
    out.sort(key=lambda x: int(x["virtual_pin"]))
    return out


def _joint_params(actuator: dict[str, Any], board_class: str) -> dict[str, Any]:
    bus_servo = board_class == BOARD_CLASS_BUS_SERVO_ONLY
    return {
        "type": "bus_servo" if bus_servo else None,
        "virtual_pin": actuator["virtual_pin"],
        # physical_pin is the servo's id on the shared UART, not a board pin.
        "bus_id": actuator["physical_pin"] if bus_servo else None,
        "servo_type": str(actuator["servo_type"]).replace('"', ""),
        "actuator_model": actuator.get("model") or None,
        "offset": actuator["offset"],
        "direction": actuator["direction"],
        "scale": actuator["scale"],
        "limit_min": actuator["limit_min"],
        "limit_max": actuator["limit_max"],
        "default": actuator["default"],
    }


def _joint(
    actuator: dict[str, Any],
    board_class: str,
    urdf_limits: dict[str, tuple[float, float]],
    layout: JointLayout,
) -> Joint:
    name = actuator["urdf_joint"]
    values = _joint_params(actuator, board_class)
    limits = urdf_limits.get(name, ()) if layout.position_limits else ()
    return Joint(
        name=name,
        params=tuple(
            (param, values[param])
            for param in layout.params
            if values[param] is not None
        ),
        command_interfaces=tuple(
            CommandInterface(interface, *(limits if interface == "position" else ()))
            for interface in layout.command_interfaces
        ),
        state_interfaces=layout.state_interfaces,
    )


def control_system(
    data: dict[str, Any],
    board_id: str,
    urdf_limits: dict[str, tuple[float, float]],
    layout: JointLayout,
) -> ControlSystem:
    board_class = data["boards"][board_id]["board_class"]
    return ControlSystem(
        name=derive_ros2_hardware_name(board_id),
        joints=tuple(
            _joint(a, board_class, urdf_limits, layout)
            for a in actuators_for_board(data, board_id, enabled_only=False)
        ),
    )


def hardware_params(data: dict[str, Any], board_id: str) -> tuple[tuple[str, str], ...]:
    return (
        ("node_name", derive_ros2_node_name(board_id)),
        ("publisher_topic", data["boards"][board_id]["topic_actuators"]),
    )


def torque_enable_controller_name(trajectory_name: str) -> str:
    """
    Name of the forward controller bound to ``torque_enable``.

    ``so_arm_controller`` becomes ``so_arm_torque_enable_controller``.
    """
    suffix = "_controller"
    if trajectory_name.endswith(suffix):
        stem = trajectory_name[: -len(suffix)]
        return f"{stem}_torque_enable_controller"
    return f"{trajectory_name}_torque_enable"


def board_controllers(data: dict[str, Any], board_id: str) -> tuple[Controller, ...]:
    trajectory = data["boards"][board_id]["controller"]
    joints = tuple(
        a["urdf_joint"] for a in actuators_for_board(data, board_id, enabled_only=False)
    )
    return (
        Controller(
            name=trajectory["name"],
            controller_type=trajectory["type"],
            parameters=(
                ("interpolate_from_desired_state", True),
                ("allow_nonzero_velocity_at_trajectory_end", False),
                ("joints", joints),
                ("command_interfaces", ("position",)),
                ("state_interfaces", ("position",)),
            ),
        ),
        Controller(
            name=torque_enable_controller_name(trajectory["name"]),
            controller_type="forward_command_controller/ForwardCommandController",
            parameters=(
                ("joints", joints),
                ("interface_name", TORQUE_ENABLE_INTERFACE),
            ),
        ),
    )


def unactuated_joints(
    data: dict[str, Any],
    urdf_joints: set[str],
    mimic_joints: set[str] | None = None,
) -> list[str]:
    """
    Joints published at default via broadcaster, not listed on Lucy hardware blocks.

    Every actuator (enabled or not) is exported under ``ros2_control`` and trajectory
    controllers; only **non-actuator** URDF joints (passive / unmapped) need
    ``extra_joints`` so ``joint_state_broadcaster`` can publish them for TF.

    ``<mimic>`` joints are excluded: ``robot_state_publisher`` derives their position
    from the joint they follow, but only for names absent from ``/joint_states``
    (it inserts, it does not overwrite). Publishing them here at 0.0 would pin them.
    """
    actuated = {a["urdf_joint"] for a in data["actuators"]}
    extra = sorted(urdf_joints - actuated - (mimic_joints or set()))
    return extra
