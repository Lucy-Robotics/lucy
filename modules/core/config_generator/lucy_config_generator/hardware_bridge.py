# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Host bridges of the hardware backend, and the calibration gate in front of them."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Sequence
import xml.etree.ElementTree as ET

import yaml

from .data_dir import resolve_config_dir
from .generated_files import generated_files
from .robot_paths import load_robot_launch_defaults
from .schema import derive_ros2_node_name
from .uncalibrated import missing_physical_limits

# Robot package `bridge:` value -> (colcon package, executable), as for `ros2 run`.
BRIDGE_EXECUTABLES = {
    "host": ("lucy_host", "host-firmware"),
    "mcu_bridge": ("lucy_mcu_bridge", "mcu-bridge"),
}
UNREADABLE_CONFIG = "(hardware config unreadable)"
STOP_TIMEOUT_S = 8.0


def read_hardware_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def uncalibrated_actuators(hardware_yaml: Path) -> list[str]:
    try:
        data = yaml.safe_load(hardware_yaml.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return [UNREADABLE_CONFIG]
    if not isinstance(data, dict):
        return [UNREADABLE_CONFIG]
    return missing_physical_limits(data)


def mcu_boards(data: dict) -> list[tuple[str, str]]:
    """Return ``(node_name, serial_id)`` per board of the hardware YAML (``""``: no serial)."""
    return [
        (
            derive_ros2_node_name(board_id),
            str((board or {}).get("serial_id") or "").strip(),
        )
        for board_id, board in (data.get("boards") or {}).items()
    ]


def ros2_control_nodes(urdf_xml: str) -> set[str]:
    """``node_name`` of every ros2_control hardware block in the expanded URDF."""
    params = ET.fromstring(urdf_xml).iterfind(
        'ros2_control/hardware/param[@name="node_name"]'
    )
    return {param.text.strip() for param in params if param.text}


def bridge_processes(
    bridge: str, hardware: dict, urdf_xml: str
) -> list[tuple[str, list[str]]]:
    """
    Return ``(node_name, argv tail)`` for each bridge process to start.

    ``host``: one per ros2_control node of the URDF (it maps that node's shared memory).
    ``mcu_bridge``: one per board of the hardware YAML that the URDF drives. The bridge
    finds its board by ``serial_id``, or takes the first RP2040/Mega it sees when none is
    given: fine with one board, ambiguous with several, where boards without a
    ``serial_id`` are left out.
    """
    nodes = ros2_control_nodes(urdf_xml)
    if bridge == "host":
        return [(node, [node]) for node in sorted(nodes)]
    if bridge == "mcu_bridge":
        boards = [(n, s) for n, s in mcu_boards(hardware) if n in nodes]
        if len(boards) == 1:
            node, serial = boards[0]
            return [(node, [node, serial] if serial else [node])]
        return [(node, [node, serial]) for node, serial in boards if serial]
    raise ValueError(
        f"unknown bridge {bridge!r} (expected {', '.join(BRIDGE_EXECUTABLES)})"
    )


def bridge_executable(bridge: str, prefixes: Sequence[str] | None = None) -> str:
    """Path of the bridge executable, looked up in the ament prefixes like ``ros2 run``."""
    package, executable = BRIDGE_EXECUTABLES[bridge]
    if prefixes is None:
        prefixes = os.environ.get("AMENT_PREFIX_PATH", "").split(os.pathsep)
    for prefix in filter(None, prefixes):
        lib_dir = Path(prefix) / "lib" / package
        for candidate in (lib_dir / executable, lib_dir / f"{executable}.exe"):
            if candidate.is_file():
                return str(candidate)
    raise LookupError(
        f"{package} is not built (`ros2 run {package} {executable}` would fail): "
        "run `pixi run firmware-setup`, then `pixi run build`"
    )


def declared_bridge(robot_root: Path) -> str:
    bridge = load_robot_launch_defaults(robot_root).get("bridge", "").lower()
    if bridge not in BRIDGE_EXECUTABLES:
        raise ValueError(
            f"{robot_root.name}/config/control.launch.yaml must name its bridge: "
            + " or ".join(BRIDGE_EXECUTABLES)
            + (f", not {bridge!r}" if bridge else "")
        )
    return bridge


def source_yaml(robot_root: Path) -> Path:
    files = generated_files(resolve_config_dir(robot_root.name))
    return files.source_yaml or files.ros2_control_dir / "source.yaml"


def check_calibrated(robot_root: Path) -> int:
    missing = uncalibrated_actuators(source_yaml(robot_root))
    if missing:
        print(
            "calibration required: no physical limits for "
            + ", ".join(missing)
            + "; ros2_control stays off until a calibrated preset is activated",
            file=sys.stderr,
        )
        return 1
    return 0


def stop_all(children: list[subprocess.Popen]) -> None:
    for child in children:
        if child.poll() is None:
            child.terminate()
    deadline = time.monotonic() + STOP_TIMEOUT_S
    for child in children:
        try:
            child.wait(max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def run_bridges(robot_root: Path, urdf: Path) -> int:
    bridge = declared_bridge(robot_root)
    hardware = read_hardware_yaml(source_yaml(robot_root))
    processes = bridge_processes(bridge, hardware, urdf.read_text(encoding="utf-8"))
    if not processes:
        print(f"{bridge}: nothing to drive in this robot", file=sys.stderr)
        return 1
    executable = bridge_executable(bridge)
    children = []
    for node, args in processes:
        print(f"starting {bridge} {' '.join(args)}", flush=True)
        children.append(subprocess.Popen([executable, *args]))

    def terminate(*_: object) -> None:
        stop_all(children)
        sys.exit(0)

    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGINT, terminate)
    while all(child.poll() is None for child in children):
        time.sleep(0.2)
    stop_all(children)
    codes = [child.returncode for child in children]
    return next((code for code in codes if code), 1)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hardware backend bridges.")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser(
        "check", help="fail while an actuator has no physical limits"
    )
    check.add_argument("robot_root", type=Path)
    run = sub.add_parser("run", help="run the host bridges of the robot until stopped")
    run.add_argument("robot_root", type=Path)
    run.add_argument("urdf", type=Path)
    args = parser.parse_args(argv)
    robot_root = args.robot_root.resolve()
    try:
        if args.command == "check":
            return check_calibrated(robot_root)
        return run_bridges(robot_root, args.urdf)
    except (ValueError, LookupError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
