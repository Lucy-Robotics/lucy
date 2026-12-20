#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from firmware_cargo_env import configure_cargo_homes
from firmware_cargo_env import require_pixi_env
from firmware_log import enable_ansi
from firmware_log import get_logger
from lucy_config_pipeline.core.pipeline.uf2 import elf_to_uf2

log = get_logger()

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())
RP2040_CRATE = ROOT / "modules" / "backends" / "hardware" / "firmwares" / "rp2040"
TARGET = "thumbv6m-none-eabi"
ARTIFACTS = RP2040_CRATE / "target" / "lucy"
CONFIG_ENV = "LUCY_SERVO2040_BOARD_CONFIG"
SERIAL_ENV = "DEVICE_SERIAL_NUMBER"


def load_hardware(robot: str) -> tuple[dict, Path]:
    try:
        from lucy_config_generator.data_dir import resolve_config_dir
    except ImportError:
        raise SystemExit("lucy_config_generator not found: run `pixi run build` first")
    path = resolve_config_dir(robot) / "active.yaml"
    if not path.is_file():
        path = ROOT / "modules" / "robots" / robot / "config" / "robot_definition.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}, path


def pick_board(data: dict, path: Path, board_id: str) -> dict:
    boards = data.get("boards") or {}
    if board_id not in boards:
        with_buses = [b for b, d in boards.items() if "buses" in d]
        raise SystemExit(
            f"{board_id!r} is not a board of {path}; boards with buses: {', '.join(with_buses) or 'none'}"
        )
    if "buses" not in boards[board_id]:
        raise SystemExit(f"{board_id} has no `buses` in {path}: only boards declaring buses get this firmware")
    return boards[board_id]


def render_config(data: dict, board_id: str) -> str:
    try:
        from lucy_config_generator.buses import expand_buses
        from lucy_config_generator.generate import _jinja_env
        from lucy_config_generator.schema import validate_hardware_yaml
        from lucy_config_generator.servo2040_board import render_firmware_servo2040
    except ImportError:
        raise SystemExit("lucy_config_generator not found: run `pixi run build` first")
    try:
        validate_hardware_yaml(data)
    except ValueError as error:
        raise SystemExit(f"invalid hardware YAML: {error}")
    data, _ = expand_buses(data)
    return render_firmware_servo2040(data, board_id, _jinja_env())


def build_environment(config: Path, serial_id: str) -> dict[str, str]:
    env = {**os.environ, CONFIG_ENV: str(config)}
    if serial_id:
        env[SERIAL_ENV] = serial_id
    else:
        env.pop(SERIAL_ENV, None)
    return env


def elf_path() -> Path:
    target_dir = Path(os.environ.get("CARGO_TARGET_DIR") or RP2040_CRATE / "target")
    return target_dir / TARGET / "release" / "rp2040"


def main(argv: list[str] | None = None) -> int:
    enable_ansi()
    parser = argparse.ArgumentParser(description="Build the rp2040 firmware of one Servo2040 board")
    parser.add_argument("board", help="board id in the hardware YAML, e.g. rp2040_torso_head")
    parser.add_argument(
        "--robot",
        default=os.environ.get("LUCY_ROBOT_PACKAGE", "inmoov_i2_urdf"),
        help="robot package under modules/robots/ (default: $LUCY_ROBOT_PACKAGE or inmoov_i2_urdf)",
    )
    args = parser.parse_args(argv)

    data, path = load_hardware(args.robot)
    board = pick_board(data, path, args.board)
    serial_id = str(board.get("serial_id") or "").strip()
    if not serial_id:
        log.warning("serial_id is empty: the firmware gets no USB serial, so several boards cannot be told apart")

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    config = ARTIFACTS / f"config_{args.board}.rs"
    config.write_text(render_config(data, args.board), encoding="utf-8")

    configure_cargo_homes(require_pixi_env())
    command = ["cargo", "build", "--release", "--target", TARGET, "--features", "servo2040"]
    log.info("$ " + " ".join(command))
    if subprocess.run(command, cwd=RP2040_CRATE, env=build_environment(config, serial_id), check=False).returncode:
        raise SystemExit("cargo build failed")

    image = ARTIFACTS / f"{args.board}.uf2"
    image.write_bytes(elf_to_uf2(elf_path().read_bytes()))
    log.info(f"Built {image}")
    log.info("Not flashed. Hold BOOTSEL while plugging the board in, then copy this file to the RPI-RP2 drive.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
