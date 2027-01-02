# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Exec one firmware bridge of a robot board, for a lucyd unit.

``bridge_exec.py <robot_root> <board_id> <run_dir>``: the robot module declares one
unit per board (the boards are fixed per robot), this resolves what only the runtime
knows: the board's ``serial_id`` in the run folder's config. The bridge replaces this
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
from lucy_config_generator.publish import SOURCE_FILE
from lucy_config_generator.robot_paths import load_robot_launch_defaults
from lucy_config_generator.schema import derive_ros2_node_name
from lucy_config_generator.servo_args import servo_args
import yaml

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


def hardware_yaml_of(run_dir: Path) -> Path:
    hardware_yaml = run_dir / SOURCE_FILE
    if not hardware_yaml.is_file():
        raise LookupError(
            f"{hardware_yaml} is missing: hardware.urdf@ writes it, "
            "start the robot by its robot@ target"
        )
    return hardware_yaml


def read_boards(hardware_yaml: Path) -> dict:
    """The ``boards`` mapping of the hardware config the stack runs on."""
    try:
        data = yaml.safe_load(hardware_yaml.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{hardware_yaml} is unreadable: {error}") from error
    boards = data.get("boards") if isinstance(data, dict) else None
    if not isinstance(boards, dict):
        raise ValueError(f"{hardware_yaml} has no boards")
    return boards


def bridge_argv(
    bridge: str, board_id: str, boards: dict, run_dir: Path
) -> list[str]:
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
                f"{board_id}: no serial_id in {run_dir / SOURCE_FILE}, and the robot has "
                f"{len(boards)} boards: the bridge could not tell which one is its own. "
                "After a change of the hardware config, restart "
                f"hardware.stack@{run_dir.name}, which writes this file"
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
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args(argv)
    robot_root = args.robot_root.resolve()
    try:
        bridge = declared_bridge(robot_root)
        hardware_yaml = hardware_yaml_of(args.run_dir)
        boards = read_boards(hardware_yaml)
        require_actuator_drivers(hardware_yaml)
        command = [
            bridge_executable(bridge),
            *bridge_argv(bridge, args.board_id, boards, args.run_dir),
        ]
        if bridge == "host":
            command += servo_args(hardware_yaml, derive_ros2_node_name(args.board_id))
    except (ValueError, LookupError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("exec", *command, flush=True)
    return run_bridge(command)


if __name__ == "__main__":
    sys.exit(main())
