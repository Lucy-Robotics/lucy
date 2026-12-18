"""Calibrating the leader arm on its own port, without a preset."""

from __future__ import annotations

import json

from conftest import Arm
from lucy_calibration.identity import decide
from lucy_calibration.sim_backend import SIM_SERIAL
import pytest
from session_support import code_of
from session_support import sweep

FOLLOWER = "FOLLOW1"


class TwoArms(Arm):

    def __init__(self, ids: list[int]) -> None:
        super().__init__(ids)
        self.selects: list[str] = []

    def select(self, serial: str) -> dict:
        self.selects.append(serial)
        return super().select(serial)

    def set_protection(self, serial: str, entries: list[dict]) -> dict:
        raise AssertionError("the leader gets no current protection")


@pytest.fixture
def arm(profile) -> TwoArms:
    return TwoArms([j["id"] for j in profile["joints"]])


@pytest.fixture
def roles(store):
    store.select_adapter(FOLLOWER)
    store.assign_leader(SIM_SERIAL)
    return store


def calibrate_leader(session, arm) -> None:
    session.command("start", "leader")
    session.command("capture_mid")
    for joint in ("Rotation", "Pitch", "Wrist_Roll", "Jaw"):
        sweep(session, arm, joint)
        session.command("accept_joint")


def test_a_leader_needs_its_port_chosen_before_it_is_calibrated(session, lock):
    assert code_of(session, "start", "leader") == "no_leader"
    assert not lock.held
    assert session.phase == "idle"


def test_the_leader_is_calibrated_on_its_port_without_a_preset(session, arm, roles):
    presets = roles.list_configs()
    calibrate_leader(session, arm)
    session.command("apply")

    assert session.phase == "idle"
    assert arm.selects == [SIM_SERIAL, FOLLOWER]
    assert arm.restores and {r["id"] for r in arm.restores[-1]} == {1, 2, 3, 4}
    assert roles.get_active_name() == "default"
    saved = json.loads(
        roles.lerobot_json_path(f"so101_leader_{SIM_SERIAL}").read_text("utf-8")
    )
    assert set(saved) == {"shoulder_pan", "shoulder_lift", "wrist_roll", "gripper"}
    assert roles.list_configs() == presets


def test_cancelling_a_leader_session_gives_the_port_back_to_the_follower(
    session, arm, roles
):
    session.command("start", "leader")
    session.command("capture_mid")
    session.command("cancel")

    assert session.phase == "idle"
    assert arm.selects == [SIM_SERIAL, FOLLOWER]
    assert session.status()["role"] == "follower"


def test_a_port_holds_one_role_at_a_time(store):
    store.select_adapter("A")
    store.assign_leader("A")
    assert (store.selected_adapter(), store.leader_adapter()) == ("", "A")
    store.select_adapter("A")
    assert (store.selected_adapter(), store.leader_adapter()) == ("A", "")


def test_the_leader_arm_may_never_be_driven(store):
    store.assign_leader("LEAD1")
    identity = decide(
        status={
            "link": "open",
            "open_serial": "LEAD1",
            "servos": [{"id": 1, "age_ms": 40}],
        },
        store=store,
        homing=None,
        joint_ids_by_actuator={},
    )
    assert identity.state == "leader"
    assert not identity.control_allowed
