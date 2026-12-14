"""Applying a finished calibration into a preset, and adopting an existing one."""

from __future__ import annotations

import json

import math

from lucy_calibration.firmware_client import FirmwareUnreachable
from lucy_calibration.session import APPLIED
from lucy_calibration.session import HALF_TURN_TICK
from lucy_calibration.session import REVIEW
from lucy_calibration.session import SessionError
from lucy_calibration.sim_backend import SIM_SERIAL
import pytest
from session_support import apply_all
from session_support import calibrate_all
from session_support import code_of
import yaml


def test_full_session_builds_a_preset_that_lerobot_tools_can_read(session, arm, store):
    calibrate_all(session, arm)
    assert session.phase == REVIEW

    session.command("apply")

    assert session.phase == APPLIED
    name = session.status()["preset"]
    preset = yaml.safe_load(store.read_named_yaml(name))
    assert (
        preset["boards"]["rp2040_so_arm"]["serial_id"] == ""
    ), "must not trigger a Pico flash"
    block = preset["calibration"]
    assert block["adapter_serial"] == SIM_SERIAL
    assert block["calibrated_at"] == "NOW"
    assert set(block["homing_offsets"]) == {"rotation", "pitch", "wrist_roll", "jaw"}

    lerobot = json.loads(store.lerobot_json_path(name).read_text())
    assert set(lerobot) == {"shoulder_pan", "shoulder_lift", "wrist_roll", "gripper"}
    assert set(lerobot["gripper"]) == {
        "id",
        "drive_mode",
        "homing_offset",
        "range_min",
        "range_max",
    }
    assert lerobot["wrist_roll"]["range_min"] == 0
    assert lerobot["wrist_roll"]["range_max"] == 4095
    # Ranges are in the homed frame, around the mid pose.
    assert (
        lerobot["gripper"]["range_min"]
        < HALF_TURN_TICK
        < lerobot["gripper"]["range_max"]
    )
    assert block["homing_offsets"]["jaw"] == lerobot["gripper"]["homing_offset"]


def test_limits_are_inset_from_the_stops_except_on_the_full_turn_joint(
    session, arm, store
):
    apply_all(session, arm)
    name = session.status()["preset"]
    lerobot = json.loads(store.lerobot_json_path(name).read_text())
    actuators = {
        a["id"]: a for a in yaml.safe_load(store.read_named_yaml(name))["actuators"]
    }

    measured = lerobot["gripper"]["range_min"] * math.tau / 4096
    assert actuators["jaw"]["limit_min"] > measured
    assert actuators["wrist_roll"]["limit_min"] == 0


def test_activating_the_preset_binds_the_adapter(session, arm, store):
    apply_all(session, arm)
    preset = session.status()["preset"]
    assert store.bound_config(SIM_SERIAL) == ""
    store.activate(preset)
    assert store.bound_config(SIM_SERIAL) == preset


def test_applying_writes_the_gripper_protection_the_profile_sets(session, arm):
    apply_all(session, arm)
    assert arm.protections == {
        4: {
            "id": 4,
            "max_torque": 500,
            "protection_current": 250,
            "overload_torque": 25,
        }
    }


@pytest.mark.parametrize("name", ["default", "../evil", "has space", "a/b"])
def test_bad_preset_names_are_refused(session, arm, name):
    calibrate_all(session, arm)
    assert code_of(session, "apply", name) == "bad_preset_name"


def test_select_adapter_is_remembered(session, store):
    session.command("select_adapter", "ABC123")
    assert store.selected_adapter() == "ABC123"
    assert code_of(session, "select_adapter", 'bad"serial') == "bad_serial"


def test_unreachable_firmware_is_reported_not_fatal(session, arm):
    def dead():
        raise FirmwareUnreachable("gone")

    arm.status = dead
    session.poll()
    assert next(c for c in session.health() if c["id"] == "firmware")["ok"] is False


def test_adopting_binds_the_active_preset_to_this_adapter(session, store):
    store.write_named_yaml("mine", store.read_named_yaml("default"))
    store.activate("mine")
    session.command("adopt")
    assert store.bound_config(SIM_SERIAL) == "mine"


def test_the_stock_preset_cannot_be_adopted(session, store):
    assert code_of(session, "adopt") == "not_calibrated"
    assert store.bound_config(SIM_SERIAL) == ""


def _store_in_servos(arm, low: int = 800, high: int = 3300) -> None:
    for sid in arm._ids:
        arm._records[sid] = {
            "id": sid,
            "homing_offset": 100 + sid,
            "min_limit": low,
            "max_limit": high,
        }


def test_the_calibration_stored_in_the_servos_becomes_the_preset(session, arm, store):
    _store_in_servos(arm)
    session.command("from_arm")
    status = session.status()
    assert status["phase"] == "idle"
    assert status["preset"] == f"so101_{SIM_SERIAL}"
    assert store.read_journal() == {}
    assert arm.halves == 0 and arm.restores == []


def test_servos_without_a_stored_calibration_are_refused(session, arm):
    for sid in arm._ids:
        arm._records[sid] = {
            "id": sid,
            "homing_offset": 0,
            "min_limit": 0,
            "max_limit": 4095,
        }
    assert code_of(session, "from_arm") == "no_stored_calibration"
    assert session.status()["phase"] != APPLIED


def test_one_replaced_servo_voids_the_stored_calibration(session, arm):
    _store_in_servos(arm)
    arm._records[3] = {"id": 3, "homing_offset": 0, "min_limit": 0, "max_limit": 4095}
    with pytest.raises(SessionError, match="Wrist_Roll has its factory settings") as e:
        session.command("from_arm")
    assert e.value.code == "no_stored_calibration"


def test_a_stored_range_that_missed_a_stop_is_refused(session, arm):
    _store_in_servos(arm, low=1500, high=2500)
    assert code_of(session, "from_arm") == "no_stored_calibration"


def test_applying_stores_the_recorded_ranges_in_the_servos(session, arm):
    apply_all(session, arm)
    calibration = session.lerobot_calibration()
    stored = {r["id"]: r for r in arm.read_homing()["homing"]}
    for c in calibration.values():
        assert stored[c["id"]]["min_limit"] == c["range_min"]
        assert stored[c["id"]]["max_limit"] == c["range_max"]
        assert stored[c["id"]]["homing_offset"] == c["homing_offset"]


def test_an_arm_calibrated_by_lucy_can_be_read_back(session, arm, store):
    apply_all(session, arm)
    applied = session.lerobot_calibration()
    session.command("cancel")
    store.clear_journal()
    arm.restores.clear()
    arm.restore_homing(
        SIM_SERIAL,
        [
            {
                "id": c["id"],
                "homing_offset": c["homing_offset"],
                "min_limit": c["range_min"],
                "max_limit": c["range_max"],
            }
            for c in applied.values()
        ],
    )
    session.poll()
    session.command("from_arm")
    assert session.status()["phase"] == "idle"
