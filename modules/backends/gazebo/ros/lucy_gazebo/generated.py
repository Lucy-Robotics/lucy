# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Sequence

import jinja2
from lucy_config_generator.control_files import CONTROLLERS_YAML
from lucy_config_generator.data_dir import backend_dir_for
from lucy_config_generator.generate import load_control_inputs
from lucy_config_generator.generate import render_controllers_yaml
from lucy_config_generator.publish import publish
from lucy_config_generator.publish import PublishedFiles
from lucy_config_generator.rendering import jinja_env
from lucy_config_generator.robot_paths import robot_description_paths
from lucy_config_generator.v1_hardware import control_system
from lucy_config_generator.v1_hardware import JointLayout
import yaml

GAZEBO_XACRO = "gazebo.xacro"
BRIDGE_YAML = "gazebo_bridge.yaml"
CAMERAS_YAML = "cameras.yaml"

_PACKAGE_DIR = Path(__file__).resolve().parent
_GAZEBO_JOINTS = JointLayout(
    params=(
        "virtual_pin",
        "servo_type",
        "offset",
        "direction",
        "scale",
        "limit_min",
        "limit_max",
        "default",
    ),
    command_interfaces=("position",),
    state_interfaces=("position",),
    position_limits=False,
)


def _gazebo_camera_entry(camera: dict[str, Any]) -> dict[str, Any] | None:
    """One Gazebo-sim camera for bridge/republish, or None when not simulated."""
    if not isinstance(camera, dict):
        return None

    topic = camera.get("topic")
    if not isinstance(topic, str) or not topic.strip():
        return None
    topic = topic.strip()

    compressed_topic = camera.get("compressed_topic")
    if not isinstance(compressed_topic, str) or not compressed_topic.strip():
        return None
    compressed_topic = compressed_topic.strip()

    external = bool(camera.get("external"))
    if external:
        gz_topic = camera.get("sim_gz_topic")
        if not isinstance(gz_topic, str) or not gz_topic.strip():
            return None
        gz_topic = gz_topic.strip()
        link = None
    else:
        link = camera.get("link")
        if not isinstance(link, str) or not link.strip():
            return None
        gz_topic = topic
        link = link.strip()
    return {
        "name": camera["name"],
        "topic": topic,
        "compressed_topic": compressed_topic,
        "gz_topic": gz_topic,
        "external": external,
        "link": link,
    }


def gazebo_bridge_cameras(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Cameras bridged in sim (robot-mounted + external world cameras)."""
    cameras: list[dict[str, Any]] = []
    if "cameras" not in data:
        return cameras
    for camera in data["cameras"]:
        entry = _gazebo_camera_entry(camera)
        if entry is not None:
            cameras.append(entry)
    return cameras


def _gazebo_xacro_cameras(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Robot-mounted gz camera sensors only (excludes external/world cameras)."""
    return [c for c in gazebo_bridge_cameras(data) if not c["external"]]


def _gazebo_sensors(data: dict[str, Any]) -> list[dict[str, Any]]:
    sensors: list[dict[str, Any]] = []
    if "sensors" not in data:
        return sensors

    tmp_dict: dict[str, list[dict[str, Any]]] = {}
    for sensor in data["sensors"]:
        if not sensor.get("enabled", True):
            continue
        board_name = sensor["board"]
        tmp_dict.setdefault(board_name, []).append({})

    for board_name, board_data in data["boards"].items():
        if board_name not in tmp_dict:
            continue
        sensors.append(
            {"topic": board_data["topic_sensors"], "sensors": tmp_dict[board_name]}
        )
    return sensors


def render_gazebo_xacro(
    data: dict[str, Any],
    board_ids: list[str],
    urdf_limits: dict[str, tuple[float, float]],
    env: jinja2.Environment,
) -> str:
    tpl = env.get_template("gazebo.xacro.j2")
    return tpl.render(
        robot_name=data.get("robot_name") or "robot",
        systems=[
            control_system(data, bid, urdf_limits, _GAZEBO_JOINTS) for bid in board_ids
        ],
        cameras=_gazebo_xacro_cameras(data),
        sensors=_gazebo_sensors(data),
    )


def render_gazebo_bridge(
    data: dict[str, Any],
    env: jinja2.Environment,
) -> str:
    tpl = env.get_template("gazebo_bridge.yaml.j2")
    return tpl.render(
        cameras=gazebo_bridge_cameras(data),
        sensors=_gazebo_sensors(data),
    )


def render_cameras(data: dict[str, Any]) -> str:
    return yaml.safe_dump(
        [
            [camera["topic"], camera["compressed_topic"]]
            for camera in gazebo_bridge_cameras(data)
        ]
    )


def ensure_gazebo_files(
    source_text: str, config_dir: Path, package_root: Path
) -> PublishedFiles:
    urdf_xacro, base_path = robot_description_paths(package_root)

    def render(source: Path, output_dir: Path, xacro_args: Sequence[str]) -> None:
        inputs = load_control_inputs(source, urdf_xacro, base_path, xacro_args)
        env = jinja_env(_PACKAGE_DIR / "templates")
        texts = {
            GAZEBO_XACRO: render_gazebo_xacro(
                inputs.data, inputs.board_ids, inputs.urdf_limits, env
            ),
            BRIDGE_YAML: render_gazebo_bridge(inputs.data, env),
            CAMERAS_YAML: render_cameras(inputs.data),
            CONTROLLERS_YAML: render_controllers_yaml(
                inputs.data, inputs.board_ids, inputs.extra_joints, env
            ),
        }
        for name, text in texts.items():
            (output_dir / name).write_text(text, encoding="utf-8")

    return publish(
        backend_dir_for(config_dir, "gazebo"),
        source_text=source_text,
        package_root=package_root,
        provider_dir=_PACKAGE_DIR,
        outputs=(GAZEBO_XACRO, BRIDGE_YAML, CAMERAS_YAML, CONTROLLERS_YAML),
        render=render,
    )
