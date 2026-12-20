from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import firmware_build_servo2040 as build  # noqa: E402

DATA = {
    "boards": {
        "rp2040_torso_head": {"buses": [{"id": "internal", "kind": "internal_pwm", "channels": 18}]},
        "rp2040_left_arm": {"internal_servo_slots": 18},
    }
}
PATH = Path("active.yaml")


def test_a_board_with_buses_is_picked():
    assert build.pick_board(DATA, PATH, "rp2040_torso_head") is DATA["boards"]["rp2040_torso_head"]


def test_an_unknown_board_lists_the_boards_that_have_buses():
    with pytest.raises(SystemExit, match="boards with buses: rp2040_torso_head"):
        build.pick_board(DATA, PATH, "nope")


def test_a_board_without_buses_is_refused():
    with pytest.raises(SystemExit, match="rp2040_left_arm has no `buses`"):
        build.pick_board(DATA, PATH, "rp2040_left_arm")


def test_the_serial_id_becomes_the_usb_serial_number():
    env = build.build_environment(Path("/tmp/config.rs"), "ABC123")
    assert env[build.SERIAL_ENV] == "ABC123"
    assert env[build.CONFIG_ENV] == "/tmp/config.rs"


def test_an_empty_serial_id_leaves_no_usb_serial_number(monkeypatch):
    monkeypatch.setenv(build.SERIAL_ENV, "left-over")
    assert build.SERIAL_ENV not in build.build_environment(Path("/tmp/config.rs"), "")


def test_the_elf_is_looked_up_in_the_cargo_target_dir(monkeypatch):
    monkeypatch.setenv("CARGO_TARGET_DIR", "/work/target")
    assert build.elf_path() == Path("/work/target/thumbv6m-none-eabi/release/rp2040")
    monkeypatch.delenv("CARGO_TARGET_DIR")
    assert build.elf_path() == build.RP2040_CRATE / "target" / build.TARGET / "release" / "rp2040"
