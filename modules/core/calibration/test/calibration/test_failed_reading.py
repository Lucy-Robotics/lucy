"""What an arm is taken for when a reading of its stored calibration fails."""

from __future__ import annotations

from lucy_calibration.firmware_client import FirmwareUnreachable
from lucy_calibration.homing_reader import HomingReader
from lucy_calibration.identity import resolve_identity
import pytest

SERIAL = "ABC123"
PROFILE = {"joints": [{"name": "Rotation", "id": 1, "min_span": 1700}]}
STORED = [{"id": 1, "homing_offset": 11, "min_limit": 800, "max_limit": 3300}]


class Arm:

    def __init__(self) -> None:
        self.serial = SERIAL
        self.age_ms = 40
        self.answers = {"ok": True, "homing": STORED}

    def status(self) -> dict:
        servos = [{"id": 1, "age_ms": self.age_ms}]
        return {"link": "open", "open_serial": self.serial, "servos": servos}

    def read_homing(self) -> dict:
        if self.answers is None:
            raise FirmwareUnreachable("timeout")
        return self.answers


@pytest.fixture(params=[None, {"ok": False, "error": "bus"}])
def failure(request):
    return request.param


@pytest.fixture
def arm():
    return Arm()


@pytest.fixture
def identify(arm, store):
    homing = HomingReader()
    return lambda: resolve_identity(
        profile=PROFILE, backend=arm, store=store, homing=homing
    )


@pytest.fixture
def calibrated(store):
    block = f"calibration:\n  adapter_serial: {SERIAL}\n  homing_offsets: {{rotation: 11}}\n"
    store.write_named_yaml("mine", store.read_named_yaml("default") + block)
    store.activate("mine")


def test_a_calibration_found_on_the_arm_stays_found(arm, identify, failure):
    found = identify()
    assert found.state == "offsets_differ"
    arm.answers = failure
    assert identify() == found


def test_a_recognised_arm_keeps_its_control(arm, identify, calibrated, failure):
    assert identify().control_allowed
    arm.answers = failure
    assert identify().control_allowed


@pytest.mark.parametrize("has_preset", [False, True])
def test_an_arm_never_read_may_not_be_driven(
    arm, identify, failure, has_preset, request
):
    if has_preset:
        request.getfixturevalue("calibrated")
    arm.answers = failure
    identity = identify()
    assert identity.state == "bus_dead"
    assert "could not be read yet" in identity.message
    assert not identity.control_allowed


def test_another_adapter_is_not_taken_for_the_last_arm(arm, identify, store, failure):
    identify()
    store.bind_adapter("OTHER", "default")
    arm.serial, arm.answers = "OTHER", failure
    assert not identify().control_allowed
    assert identify().state == "bus_dead"


def test_servos_that_went_silent_are_read_again(arm, identify, calibrated, failure):
    assert identify().control_allowed
    arm.age_ms, arm.answers = None, failure
    identify()
    arm.age_ms = 40
    assert not identify().control_allowed
    arm.answers = {"ok": True, "homing": STORED}
    assert identify().control_allowed


def test_a_replaced_servo_is_seen_by_the_next_reading(arm, identify, calibrated):
    assert identify().control_allowed
    arm.answers = {"ok": True, "homing": [{**STORED[0], "homing_offset": 0}]}
    assert identify().state == "no_binding"
