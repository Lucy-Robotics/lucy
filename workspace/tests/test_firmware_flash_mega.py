"""Unit tests for the Arduino Mega flash helper: port matching and board lookup (no hardware required)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import scripts.firmware_flash_mega as mega  # noqa: E402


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


ROBOTS = sorted(p.parents[1].name for p in mega.WORKSPACE_ROOT.glob("robots/*/config/robot_definition.yaml"))


@pytest.fixture
def user_data(monkeypatch, tmp_path):
    """Empty per-user data directory; the generator comes from the sources, built or not."""
    monkeypatch.syspath_prepend(str(mega.WORKSPACE_ROOT / "core" / "config_generator"))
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
