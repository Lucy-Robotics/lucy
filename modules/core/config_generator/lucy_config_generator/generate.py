# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Jinja2 rendering for firmware, ros2_control, and controllers."""

from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any
from typing import Sequence
import xml.etree.ElementTree as ET

import jinja2

from lucy_config_generator.rendering import jinja_env
from lucy_config_generator.rendering import render_controllers
from lucy_config_generator.schema import BOARD_CLASS_BUS_SERVO_ONLY
from lucy_config_generator.schema import BOARD_CLASS_I2C_PWM_ONLY
from lucy_config_generator.schema import BOARD_CLASS_INTERNAL_I2C_PWM
from lucy_config_generator.schema import BOARD_CLASS_INTERNAL_ONLY
from lucy_config_generator.schema import resolve_generated_files
from lucy_config_generator.schema import validate_hardware_yaml
from lucy_config_generator.uncalibrated import fill_uncalibrated
from lucy_config_generator.uncalibrated import renderable
from lucy_config_generator.uncalibrated import require_firmware_limits
from lucy_config_generator.v1_hardware import actuators_for_board
from lucy_config_generator.v1_hardware import board_controllers
from lucy_config_generator.v1_hardware import board_ids_in_yaml_order
from lucy_config_generator.v1_hardware import control_system
from lucy_config_generator.v1_hardware import hardware_params
from lucy_config_generator.v1_hardware import JointLayout
from lucy_config_generator.v1_hardware import unactuated_joints

import yaml

_LUCY_JOINTS = JointLayout(
    params=(
        "type",
        "virtual_pin",
        "bus_id",
        "servo_type",
        "actuator_model",
        "offset",
        "direction",
        "scale",
        "limit_min",
        "limit_max",
        "default",
    ),
    command_interfaces=("torque_enable", "position"),
    state_interfaces=("position", "temperature", "effort", "current", "load"),
    position_limits=True,
)


def load_hardware_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError("YAML root must be a mapping")
    return data


def _xacro_argv(
    urdf_xacro: Path,
    base_path: Path,
    controller_config: Path | None = None,
    xacro_args: Sequence[str] = (),
) -> list[str]:
    tail = [
        str(urdf_xacro),
        f"base_path:={base_path}",
        "ros2_control_dir:=",
    ]
    if controller_config is not None:
        tail.append(f"controller_config:={controller_config}")
    tail.extend(xacro_args)
    if shutil.which("xacro") is not None:
        return ["xacro", *tail]
    if importlib.util.find_spec("xacro") is not None:
        return [sys.executable, "-m", "xacro", *tail]
    if shutil.which("ros2") is not None:
        return ["ros2", "run", "xacro", "xacro", *tail]
    raise RuntimeError(
        "Need `xacro` on PATH, the xacro Python module, or `ros2` "
        "(for `ros2 run xacro xacro`) to process URDF"
    )


def _parse_urdf_joints_xml(
    urdf_xml: str,
) -> tuple[set[str], dict[str, tuple[float, float]]]:
    """Joint names and URDF ``<limit lower upper>`` (rad) for revolute/prismatic joints."""
    root = ET.fromstring(urdf_xml)
    names: set[str] = set()
    limits: dict[str, tuple[float, float]] = {}
    for j in root.findall("joint"):
        name = j.attrib.get("name")
        if not name:
            continue
        names.add(name)
        if j.attrib.get("type") not in ("revolute", "prismatic"):
            continue
        limit_el = j.find("limit")
        if limit_el is None:
            continue
        lo = limit_el.attrib.get("lower")
        hi = limit_el.attrib.get("upper")
        if lo is None or hi is None:
            continue
        limits[name] = (float(lo), float(hi))
    return names, limits


def _expand_urdf_xacro(
    urdf_xacro: Path,
    base_path: Path,
    controller_config: Path | None = None,
    xacro_args: Sequence[str] = (),
) -> str:
    if not urdf_xacro.is_file():
        raise FileNotFoundError(urdf_xacro)
    if not base_path.is_dir():
        raise FileNotFoundError(base_path)
    cmd = _xacro_argv(urdf_xacro, base_path, controller_config, xacro_args)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"xacro failed: {r.stderr}")
    return r.stdout


def urdf_joint_names(
    urdf_xacro: Path,
    base_path: Path,
    controller_config: Path | None = None,
    xacro_args: Sequence[str] = (),
) -> set[str]:
    """Joint names from processed URDF (same args as thais_urdf xacro smoke)."""
    names, _ = _parse_urdf_joints_xml(
        _expand_urdf_xacro(urdf_xacro, base_path, controller_config, xacro_args)
    )
    return names


def urdf_joint_limits(
    urdf_xacro: Path,
    base_path: Path,
    controller_config: Path | None = None,
    xacro_args: Sequence[str] = (),
) -> dict[str, tuple[float, float]]:
    """URDF position limits (rad) keyed by joint name."""
    _, limits = _parse_urdf_joints_xml(
        _expand_urdf_xacro(urdf_xacro, base_path, controller_config, xacro_args)
    )
    return limits


def _sensors_for_board(data: dict[str, Any], board_id: str) -> list[dict[str, Any]]:
    out = [s for s in data["sensors"] if s["board"] == board_id]
    out.sort(key=lambda x: int(x["virtual_pin"]))
    return out


def _sensors_for_board_firmware(
    data: dict[str, Any], board_id: str
) -> list[dict[str, Any]]:
    """Pressure rows only if their associated actuator is enabled (matches firmware C scope)."""
    enabled_ids = {a["id"] for a in data["actuators"] if a.get("enabled", True)}
    out = [
        s
        for s in data["sensors"]
        if s["board"] == board_id and s["associated_actuator"] in enabled_ids
    ]
    out.sort(key=lambda x: int(x["virtual_pin"]))
    return out


def _mimic_joint_names(urdf_xml: str) -> set[str]:
    """Names of joints carrying a ``<mimic>`` tag (position slaved to another joint)."""
    root = ET.fromstring(urdf_xml)
    return {
        j.attrib["name"]
        for j in root.findall("joint")
        if "name" in j.attrib and j.find("mimic") is not None
    }


def _firmware_template_for_board_class(board_class: str) -> str:
    if board_class == BOARD_CLASS_INTERNAL_I2C_PWM:
        return "config_internal_i2c_board.c.j2"
    if board_class == BOARD_CLASS_INTERNAL_ONLY:
        return "config_internal_only_board.c.j2"
    raise ValueError(f"unknown board_class for firmware template: {board_class!r}")


BUS_SERVO_BLOCK = 3


def render_firmware_rs(
    data: dict[str, Any],
    board_id: str,
    env: jinja2.Environment | None = None,
) -> str:
    """Render the Rust register layout for a bus-servo board."""
    env = env or jinja_env()
    actuators = actuators_for_board(data, board_id, enabled_only=False)
    slots = max((int(a["virtual_pin"]) for a in actuators), default=-1) + 1
    tpl = env.get_template("config_bus_servo_board.rs.j2")
    return tpl.render(
        board_id=board_id,
        bus_servo_block=BUS_SERVO_BLOCK,
        bus_servo_base=0,
        bus_servo_slots=slots,
    )


def render_firmware_mega(
    data: dict[str, Any],
    board_id: str,
    env: jinja2.Environment | None = None,
) -> str:
    """Render the Arduino Mega (PCA9685) board tables; only enabled actuators are driven."""
    env = env or jinja_env()
    actuators = actuators_for_board(data, board_id, enabled_only=False)
    tpl = env.get_template("config_i2c_pwm_board.rs.j2")
    return tpl.render(
        board_id=board_id,
        addresses=[
            f"0x{int(a):02X}" for a in data["boards"][board_id]["pca_addresses"]
        ],
        mega_pins=[int(p) for p in data["boards"][board_id].get("mega_pins", [])],
        joints=[
            {
                "id": a["id"],
                "default": repr(float(a["default"])),
                "limit_min": repr(float(a["limit_min"])),
                "limit_max": repr(float(a["limit_max"])),
            }
            for a in actuators
        ],
        driven=[
            {
                "id": a["id"],
                "slot": int(a["virtual_pin"]),
                "output": int(a["physical_pin"]) - 1,
            }
            for a in actuators
            if a.get("enabled", True)
        ],
    )


def render_firmware_c(
    data: dict[str, Any],
    board_id: str,
    env: jinja2.Environment | None = None,
) -> str:
    env = env or jinja_env()
    actuators = actuators_for_board(data, board_id, enabled_only=True)
    sensors = _sensors_for_board_firmware(data, board_id)
    board_class = data["boards"][board_id]["board_class"]
    tpl_name = _firmware_template_for_board_class(board_class)
    tpl = env.get_template(tpl_name)
    return tpl.render(
        board_id=board_id,
        actuators=actuators,
        sensors=sensors,
    )


def render_ros2_control_xacro(
    data: dict[str, Any],
    board_ids: list[str],
    urdf_limits: dict[str, tuple[float, float]],
    env: jinja2.Environment | None = None,
    template: str = "ros2_control.xacro.j2",
) -> str:
    env = env or jinja_env()
    tpl = env.get_template(template)
    return tpl.render(
        robot_name=data.get("robot_name") or "robot",
        blocks=[
            {
                "system": control_system(data, bid, urdf_limits, _LUCY_JOINTS),
                "hardware_params": hardware_params(data, bid),
            }
            for bid in board_ids
        ],
    )


def render_controllers_yaml(
    data: dict[str, Any],
    board_ids: list[str],
    extra_joints: list[str],
    env: jinja2.Environment | None = None,
) -> str:
    return render_controllers(
        int(data["controller_manager"]["update_rate"]),
        [c for bid in board_ids for c in board_controllers(data, bid)],
        extra_joints,
        env,
    )


def _resolve_board_ids(
    data: dict[str, Any], boards_filter: set[str] | None
) -> list[str]:
    board_ids = board_ids_in_yaml_order(data)
    if boards_filter is not None:
        board_ids = [b for b in board_ids if b in boards_filter]
        if not board_ids:
            raise ValueError("no boards left after --boards filter")
    return board_ids


@dataclass(frozen=True)
class ControlInputs:
    data: dict[str, Any]
    board_ids: list[str]
    urdf_limits: dict[str, tuple[float, float]]
    extra_joints: list[str]


def load_control_inputs(
    input_yaml: Path,
    urdf_xacro: Path,
    base_path: Path,
    xacro_args: Sequence[str] = (),
) -> ControlInputs:
    data = load_hardware_yaml(input_yaml)
    validate_hardware_yaml(data)
    urdf_xml = _expand_urdf_xacro(urdf_xacro, base_path, xacro_args=xacro_args)
    return _control_inputs(data, urdf_xml)


def _control_inputs(data: dict[str, Any], urdf_xml: str) -> ControlInputs:
    urdf_names, urdf_limits = _parse_urdf_joints_xml(urdf_xml)
    return ControlInputs(
        data=fill_uncalibrated(data, urdf_limits),
        board_ids=board_ids_in_yaml_order(data),
        urdf_limits=urdf_limits,
        extra_joints=unactuated_joints(data, urdf_names, _mimic_joint_names(urdf_xml)),
    )


def generate(
    *,
    input_yaml: Path,
    urdf_xacro: Path,
    base_path: Path,
    controller_config: Path | None = None,
    output_dir: Path,
    targets: set[str],
    boards_filter: set[str] | None,
    simulation_only: bool = False,
    xacro_args: Sequence[str] = (),
) -> None:
    """Validate YAML and write selected artifacts into output_dir."""
    data = load_hardware_yaml(input_yaml)
    validate_hardware_yaml(data)

    if simulation_only:
        ros2_control_boards = board_ids_in_yaml_order(data)
    else:
        ros2_control_boards = _resolve_board_ids(data, boards_filter)

    output_dir.mkdir(parents=True, exist_ok=True)
    names = resolve_generated_files(data)

    urdf_xml = _expand_urdf_xacro(urdf_xacro, base_path, controller_config, xacro_args)
    fw_boards = _resolve_board_ids(data, boards_filter)
    if targets & {"firmware", "all"} and not simulation_only:
        require_firmware_limits(data, fw_boards)
    inputs = _control_inputs(data, urdf_xml)
    data, urdf_limits = inputs.data, inputs.urdf_limits

    env = jinja_env()

    if targets & {"firmware", "all"} and not simulation_only:
        for bid in fw_boards:
            if data["boards"][bid]["board_class"] == BOARD_CLASS_I2C_PWM_ONLY:
                out = output_dir / f"config_{bid}.rs"
                out.write_text(render_firmware_mega(data, bid, env), encoding="utf-8")
                continue
            if data["boards"][bid]["board_class"] == BOARD_CLASS_BUS_SERVO_ONLY:
                out = output_dir / f"config_{bid}.rs"
                out.write_text(render_firmware_rs(data, bid, env), encoding="utf-8")
                continue
            text = render_firmware_c(data, bid, env)
            out = output_dir / f"config_{bid}.c"
            out.write_text(text, encoding="utf-8")

    if targets & {"ros2_control", "all"}:
        xacro_out = output_dir / names["ros2_control_xacro"]
        xacro_out.write_text(
            render_ros2_control_xacro(data, ros2_control_boards, urdf_limits, env),
            encoding="utf-8",
        )

    if targets & {"controllers", "all"}:
        yaml_out = output_dir / names["controllers_yaml"]
        yaml_out.write_text(
            render_controllers_yaml(
                data, ros2_control_boards, inputs.extra_joints, env
            ),
            encoding="utf-8",
        )


def generate_from_xacro_string_for_tests(
    data: dict[str, Any],
    urdf_xml: str,
    targets: set[str],
    boards_filter: set[str] | None = None,
    simulation_only: bool = False,
) -> dict[str, str]:
    """In-process generation for unit tests (no xacro binary). Returns name->content."""
    validate_hardware_yaml(data)
    if simulation_only:
        board_ids = board_ids_in_yaml_order(data)
        firmware_boards = board_ids
    else:
        board_ids = _resolve_board_ids(data, boards_filter)
        firmware_boards = board_ids
    urdf_names, urdf_limits = _parse_urdf_joints_xml(urdf_xml)
    data = renderable(data, urdf_limits, targets, simulation_only, firmware_boards)
    extra = unactuated_joints(data, urdf_names, _mimic_joint_names(urdf_xml))
    names = resolve_generated_files(data)
    env = jinja_env()
    out: dict[str, str] = {}
    if targets & {"firmware", "all"} and not simulation_only:
        for bid in firmware_boards:
            if data["boards"][bid]["board_class"] == BOARD_CLASS_I2C_PWM_ONLY:
                out[f"config_{bid}.rs"] = render_firmware_mega(data, bid, env)
                continue
            if data["boards"][bid]["board_class"] == BOARD_CLASS_BUS_SERVO_ONLY:
                out[f"config_{bid}.rs"] = render_firmware_rs(data, bid, env)
                continue
            out[f"config_{bid}.c"] = render_firmware_c(data, bid, env)
    if targets & {"ros2_control", "all"}:
        out[names["ros2_control_xacro"]] = render_ros2_control_xacro(
            data, board_ids, urdf_limits, env
        )
    if targets & {"controllers", "all"}:
        out[names["controllers_yaml"]] = render_controllers_yaml(
            data, board_ids, extra, env
        )
    return out
