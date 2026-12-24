# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Exec one firmware bridge of a robot board, for a lucyd unit.

``bridge_exec.py <robot_root> <board_id>``: the robot module declares one unit per
board (the boards are fixed per robot), this resolves what only the runtime knows:
the board's ``serial_id`` in the active hardware config. The bridge replaces this
process (``execvp``), so lucyd signals and supervises the bridge itself. Windows cannot
replace a process: there this one stays as the parent until the bridge exits.

The bridge kind (``host`` or ``mcu_bridge``) is the one the robot names in
``config/control.launch.yaml``.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
from typing import Sequence

from lucy_config_generator.actuators import require_actuator_drivers
from lucy_config_generator.control_rate import read_rate_hz
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_generator.generated_files import generated_files
from lucy_config_generator.robot_paths import load_robot_launch_defaults
from lucy_config_generator.schema import derive_ros2_node_name
import yaml

RATE_ENV = "LUCY_CONTROL_RATE_HZ"

# Robot `bridge:` value -> (colcon package, executable), as for `ros2 run`.
BRIDGE_EXECUTABLES = {
    "host": ("lucy_host", "host-firmware"),
    "mcu_bridge": ("lucy_mcu_bridge", "mcu-bridge"),
}


def declared_bridge(robot_root: Path) -> str:
    bridge = load_robot_launch_defaults(robot_root).get("bridge", "").lower()
    if bridge not in BRIDGE_EXECUTABLES:
        raise ValueError(
            f"{robot_root.name}/config/control.launch.yaml must name its bridge: "
            + " or ".join(BRIDGE_EXECUTABLES)
            + (f", not {bridge!r}" if bridge else "")
        )
    return bridge


def hardware_yaml_of(robot_root: Path) -> Path:
    files = generated_files(resolve_config_dir(robot_root.name))
    return files.source_yaml or files.ros2_control_dir / "source.yaml"


def read_boards(hardware_yaml: Path) -> dict:
    """The ``boards`` mapping of the active hardware config (``{}`` when unreadable)."""
    try:
        data = yaml.safe_load(hardware_yaml.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    boards = data.get("boards") if isinstance(data, dict) else None
    return boards if isinstance(boards, dict) else {}


def bridge_argv(bridge: str, board_id: str, boards: dict) -> list[str]:
    """
    Arguments after the executable: the ros2_control node, plus the serial when set.

    ``mcu_bridge`` finds its board by ``serial_id``, or takes the first board it sees
    when none is given: fine with one board, ambiguous with several, so a robot with
    several boards must give each one its ``serial_id``.
    """
    node = derive_ros2_node_name(board_id)
    serial = str((boards.get(board_id) or {}).get("serial_id") or "").strip()
    if bridge == "mcu_bridge":
        if not serial and len(boards) > 1:
            raise ValueError(
                f"{board_id}: no serial_id in the hardware config, and the robot has "
                f"{len(boards)} boards: the bridge could not tell which one is its own"
            )
        return [node, serial] if serial else [node]
    return [node]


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
    if (Path(__file__).resolve().parents[4] / ".lucy" / "packages").is_dir():
        raise LookupError(f"The firmware of this robot is not installed. To compile it: lucy add {package.removeprefix('lucy_')}")
    raise LookupError(
        f"{package} is not built (`ros2 run {package} {executable}` would fail): "
        "run `pixi run firmware-setup`, then `pixi run build`"
    )


def run_bridge(command: Sequence[str]) -> int:
    """
    Hand this process over to the bridge.

    On Windows ``execvp`` starts a child and exits at once, and lucyd kills what a unit
    leaves behind: wait for the bridge instead. A stop (Ctrl+Break) reaches both
    processes; this one ignores it so the bridge has the time to release the torque.
    """
    if os.name != "nt":
        os.execvp(command[0], command)
    for stop in (signal.SIGINT, signal.SIGBREAK):
        signal.signal(stop, lambda *_: None)
    return subprocess.Popen(command).wait()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exec the firmware bridge of one board.")
    parser.add_argument("robot_root", type=Path)
    parser.add_argument("board_id")
    parser.add_argument(
        "--controllers", type=Path, help="turn at the update_rate of this controllers.yaml"
    )
    args = parser.parse_args(argv)
    robot_root = args.robot_root.resolve()
    try:
        bridge = declared_bridge(robot_root)
        hardware_yaml = hardware_yaml_of(robot_root)
        require_actuator_drivers(hardware_yaml)
        command = [
            bridge_executable(bridge),
            *bridge_argv(bridge, args.board_id, read_boards(hardware_yaml)),
        ]
        if args.controllers:
            os.environ[RATE_ENV] = str(read_rate_hz(args.controllers))
    except (ValueError, LookupError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("exec", *command, flush=True)
    return run_bridge(command)


if __name__ == "__main__":
    sys.exit(main())
