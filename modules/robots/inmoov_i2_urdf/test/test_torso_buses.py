from __future__ import annotations

from pathlib import Path

import pytest
import yaml

buses = pytest.importorskip("lucy_config_generator.buses")
board_module = pytest.importorskip("lucy_config_generator.servo2040_board")
generate = pytest.importorskip("lucy_config_generator.generate")

DEFINITION = Path(__file__).resolve().parents[1] / "config" / "robot_definition.yaml"
TORSO = "rp2040_torso_head"


@pytest.fixture(scope="module")
def expanded():
    data = yaml.safe_load(DEFINITION.read_text(encoding="utf-8"))
    data, errors = buses.expand_buses(data)
    assert errors == []
    return data


def test_the_torso_board_has_the_servo2040_pads_and_one_pca9685_at_0x40(expanded):
    declared = yaml.safe_load(DEFINITION.read_text(encoding="utf-8"))["boards"][TORSO][
        "buses"
    ]
    assert [b["kind"] for b in declared] == ["internal_pwm", "i2c_pca9685"]
    assert declared[0]["channels"] == 18
    assert declared[1]["address"] == 0x40
    assert expanded["boards"][TORSO]["internal_servo_slots"] == 34


def test_the_arm_boards_keep_their_18_internal_slots(expanded):
    for board in ("rp2040_left_arm", "rp2040_right_arm"):
        assert expanded["boards"][board]["internal_servo_slots"] == 18


def test_every_torso_servo_keeps_its_pin_after_expansion(expanded):
    pins = [a["physical_pin"] for a in expanded["actuators"] if a["board"] == TORSO]
    assert pins and len(pins) == len(set(pins))
    assert max(pins) <= 34


def test_the_shipped_definition_renders_a_firmware_table_that_drives_nothing(expanded):
    rendered = board_module.render_firmware_servo2040(
        expanded, TORSO, generate._jinja_env()
    )
    assert "pub const PWM_SERVOS: [PwmServo; 0]" in rendered
    assert "pub const PCA_SERVOS: [PcaServo; 0]" in rendered
    assert "PcaBus { address: 0x40, frequency_hz: 50 }" in rendered
