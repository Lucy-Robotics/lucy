"""Unit tests for the Arduino Mega flash helper: port matching and board lookup (no hardware required)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import firmware_flash_mega as mega  # noqa: E402


def _ports(monkeypatch, *ports):
    monkeypatch.setattr(mega.list_ports, "comports", lambda: [SimpleNamespace(**p) for p in ports])


MEGA_A = {"device": "/dev/ttyACM0", "vid": 0x2341, "pid": 0x0042, "serial_number": "AAA"}
MEGA_B = {"device": "/dev/ttyACM1", "vid": 0x2341, "pid": 0x0042, "serial_number": "BBB"}
PICO = {"device": "/dev/ttyACM2", "vid": 0x2E8A, "pid": 0x0003, "serial_number": "BBB"}


def test_serial_id_picks_its_mega_among_several(monkeypatch):
    _ports(monkeypatch, MEGA_A, PICO, MEGA_B)
    assert mega.find_port("BBB") == "/dev/ttyACM1"


def test_empty_serial_id_uses_the_only_mega(monkeypatch):
    _ports(monkeypatch, PICO, MEGA_A)
    assert mega.find_port("") == "/dev/ttyACM0"


def test_empty_serial_id_refuses_to_guess_between_megas(monkeypatch):
    _ports(monkeypatch, MEGA_A, MEGA_B)
    with pytest.raises(SystemExit, match="2 Megas"):
        mega.find_port("")


def test_unknown_serial_id_lists_what_is_plugged(monkeypatch):
    _ports(monkeypatch, MEGA_A)
    with pytest.raises(SystemExit, match="ttyACM0=AAA"):
        mega.find_port("ZZZ")


ROBOTS = sorted(p.parents[1].name for p in mega.ROOT.glob("modules/robots/*/config/robot_definition.yaml"))


@pytest.fixture
def user_data(monkeypatch, tmp_path):
    """Empty per-user data directory; the generator comes from the sources, built or not."""
    monkeypatch.syspath_prepend(str(mega.ROOT / "modules" / "core" / "config_generator"))
    monkeypatch.setenv("LUCY_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    return tmp_path


def _write_active(hardware_dir, serial_id):
    hardware_dir.mkdir(parents=True)
    (hardware_dir / "active.yaml").write_text(
        f"boards:\n  mega_right:\n    board_class: i2c_pwm_only\n    serial_id: {serial_id}\n", encoding="utf-8"
    )


@pytest.mark.parametrize("robot", ROBOTS)
def test_board_comes_from_the_users_active_preset(robot, user_data):
    _write_active(user_data / "robots" / robot / "hardware", "AAA")
    assert mega.load_board(robot, "mega_right")[1]["serial_id"] == "AAA"


def test_config_dir_override_is_followed_like_a_launch(monkeypatch, user_data):
    _write_active(user_data / "custom", "BBB")
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(user_data / "custom"))
    assert mega.load_board("inmoov_i2_urdf", "mega_right")[1]["serial_id"] == "BBB"


@pytest.mark.parametrize("robot", ROBOTS)
def test_board_lookup_falls_back_to_the_robot_definition(robot, user_data):
    with pytest.raises(SystemExit, match=rf"robots.{robot}.config.robot_definition\.yaml; Mega boards: none"):
        mega.load_board(robot, "mega_right")


@pytest.fixture
def fake_flash(monkeypatch, tmp_path, user_data):
    """Every command of main() is recorded with whether the firmware lock was held."""
    from lucy_config_generator import generate, schema
    from lucy_config_generator.file_lock import LockBusy, firmware_lock

    crate = tmp_path / "hardware" / "firmwares" / "arduino_mega"
    crate.mkdir(parents=True)
    commands = []

    def record(cmd, cwd=None):
        try:
            with firmware_lock(tmp_path / "hardware"):
                commands.append((cmd[0], "free"))
        except LockBusy:
            commands.append((cmd[0], "held"))

    monkeypatch.setattr(mega, "MEGA_CRATE", crate)
    monkeypatch.setattr(mega, "MEGA_ARTIFACTS", crate / "target" / "lucy")
    monkeypatch.setattr(mega, "load_board", lambda *_args: ({}, {"serial_id": ""}))
    monkeypatch.setattr(mega.shutil, "which", lambda tool: tool)
    monkeypatch.setattr(mega, "require_pixi_env", lambda: tmp_path)
    monkeypatch.setattr(mega, "configure_cargo_homes", lambda _prefix: None)
    monkeypatch.setattr(mega, "run", record)
    monkeypatch.setattr(schema, "validate_hardware_yaml", lambda _data: None)
    monkeypatch.setattr(generate, "render_firmware_mega", lambda *_args: "table")
    monkeypatch.setenv("LUCY_MEGA_BOARD_CONFIG", "")
    monkeypatch.setattr(sys, "argv", ["flash", "mega_right", "--port", "/dev/fake"])
    return SimpleNamespace(source=tmp_path / "hardware", table=crate / "target/lucy/config_mega_right.rs", commands=commands)


def test_build_and_flash_hold_the_firmware_sources(fake_flash):
    from lucy_config_generator.file_lock import firmware_lock

    assert mega.main() == 0
    assert fake_flash.commands == [("cargo", "held"), ("avrdude", "held")]
    with firmware_lock(fake_flash.source):
        pass


def test_busy_firmware_sources_stop_before_the_table(fake_flash):
    from lucy_config_generator.file_lock import firmware_lock

    with firmware_lock(fake_flash.source):
        with pytest.raises(SystemExit, match="firmware sources are in use"):
            mega.main()
    assert fake_flash.commands == []
    assert not fake_flash.table.exists()
