"""Choosing the servo models of the arm at the review step."""

from __future__ import annotations

import json

from lucy_config_generator import actuators
import pytest
from session_support import apply_all
from session_support import calibrate_all
from session_support import code_of
from session_support import patch_status
from session_support import reborn_session
from session_support import sweep
from sim_backend import SIM_SERIAL
import yaml

AT_12V = "sts3215/12v_345"
AT_7V4 = "sts3215/7v4_345"
DRIVER = "sts3215: {protocol: feetech, variants: {12v_345: {}, 7v4_345: {}}}"
JAW_AT_7V4 = json.dumps({"jaw": AT_7V4})


@pytest.fixture(autouse=True)
def robot_at_12v(store, tmp_path, monkeypatch):
    index = tmp_path / "ament" / actuators.INDEX / "lucy_feetech"
    index.parent.mkdir(parents=True)
    index.write_text(DRIVER, encoding="utf-8")
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "ament"))
    actuators.catalogue.cache_clear()
    template = yaml.safe_load(store.read_named_yaml("default"))
    for actuator in template["actuators"]:
        actuator["model"] = AT_12V
    store.write_named_yaml("default", yaml.safe_dump(template, sort_keys=False))
    yield
    actuators.catalogue.cache_clear()


def proposed(session) -> dict[str, str]:
    return {j["actuator"]: j["model"] for j in session.status()["joints"]}


def saved(session, store) -> dict:
    preset = yaml.safe_load(store.read_named_yaml(session.status()["preset"]))
    return preset.get("fitted_actuators") or {}


def test_the_review_proposes_the_model_of_each_joint_and_its_choices(session, arm):
    calibrate_all(session, arm)
    ids = ["rotation", "pitch", "wrist_roll", "jaw"]
    assert proposed(session) == dict.fromkeys(ids, AT_12V)
    assert session.status()["model_choices"] == {
        i: {"default": AT_12V, "options": [AT_12V, AT_7V4]} for i in ids
    }


def test_the_chosen_model_is_saved_in_the_preset(session, arm, store):
    calibrate_all(session, arm)
    session.command("fit_actuators", JAW_AT_7V4)
    assert proposed(session)["jaw"] == AT_7V4
    session.command("apply")
    assert saved(session, store) == {"jaw": AT_7V4}


def test_a_known_model_can_be_set_back_to_the_one_of_the_robot(session, arm, store):
    text = store.read_named_yaml("default")
    store.write_named_yaml("mine", f"{text}fitted_actuators: {JAW_AT_7V4}\n")
    store.bind_adapter(SIM_SERIAL, "mine")
    calibrate_all(session, arm)
    assert proposed(session)["jaw"] == AT_7V4
    session.command("fit_actuators", json.dumps({"jaw": AT_12V}))
    session.command("apply")
    assert saved(session, store) == {}


def test_the_choice_outlives_a_redone_joint_and_a_return_to_the_review(
    session, arm, store
):
    apply_all(session, arm)
    session.command("back_to_review")
    session.command("fit_actuators", JAW_AT_7V4)
    sweep(session, arm, "Jaw")
    session.command("accept_joint")
    session.command("apply")
    assert saved(session, store) == {"jaw": AT_7V4}


def test_the_choice_outlives_a_crash(session, arm, store, profile, lock):
    calibrate_all(session, arm)
    session.command("fit_actuators", JAW_AT_7V4)
    reborn = reborn_session(arm, store, profile, lock)
    reborn.command("resume")
    assert proposed(reborn)["jaw"] == AT_7V4
    reborn.command("apply")
    assert saved(reborn, store) == {"jaw": AT_7V4}


def test_the_next_session_does_not_inherit_the_choice(session, arm):
    calibrate_all(session, arm)
    session.command("fit_actuators", JAW_AT_7V4)
    session.command("cancel")
    calibrate_all(session, arm)
    assert proposed(session)["jaw"] == AT_12V


@pytest.mark.parametrize(
    ("argument", "code"),
    [
        ("", "bad_models"),
        ("[]", "bad_models"),
        ('{"claw": "sts3215/7v4_345"}', "unknown_actuator"),
        ('{"jaw": "sts3215/5v"}', "unknown_model"),
    ],
)
def test_a_wrong_choice_is_refused_and_changes_nothing(session, arm, argument, code):
    calibrate_all(session, arm)
    before = proposed(session)
    assert code_of(session, "fit_actuators", argument) == code
    assert proposed(session) == before


def test_an_unreadable_default_preset_is_reported_at_the_review(session, arm, store):
    session.command("start")
    session.command("capture_mid")
    for name in ("Rotation", "Pitch"):
        sweep(session, arm, name)
        session.command("accept_joint")
    session.command("accept_joint", "override")
    sweep(session, arm, "Jaw")
    store.write_named_yaml("default", "actuators: [")
    assert code_of(session, "accept_joint") == "models_unreadable"
    assert session.status()["phase"] == "review"


def test_models_are_not_chosen_while_the_arm_is_being_calibrated(session):
    session.command("start")
    assert code_of(session, "fit_actuators", JAW_AT_7V4) == "wrong_phase"


def test_a_model_chosen_before_the_start_is_saved_in_the_preset(session, arm, store):
    session.command("fit_actuators", JAW_AT_7V4)
    assert store.read_journal() == {}
    calibrate_all(session, arm)
    assert proposed(session)["jaw"] == AT_7V4
    session.command("apply")
    assert saved(session, store) == {"jaw": AT_7V4}


def test_the_models_of_the_active_preset_are_proposed_before_the_start(session, store):
    assert proposed(session)["jaw"] == AT_12V
    text = store.read_named_yaml("default")
    store.write_named_yaml("mine", f"{text}fitted_actuators: {JAW_AT_7V4}\n")
    store.activate("mine")
    session.poll()
    assert proposed(session)["jaw"] == AT_7V4


def test_a_choice_made_before_the_start_outlives_a_preset_change(session, store):
    session.command("fit_actuators", JAW_AT_7V4)
    store.write_named_yaml("other", store.read_named_yaml("default"))
    session.poll()
    assert proposed(session)["jaw"] == AT_7V4


def test_another_arm_does_not_get_the_choice(session, arm):
    session.command("fit_actuators", JAW_AT_7V4)
    patch_status(arm, lambda status: status.update(open_serial="ANOTHERARM"))
    session.poll()
    assert proposed(session)["jaw"] == AT_12V


def test_the_active_preset_is_not_adopted_with_other_servos(session, store):
    store.write_named_yaml("mine", store.read_named_yaml("default"))
    store.activate("mine")
    session.command("fit_actuators", JAW_AT_7V4)
    assert code_of(session, "adopt") == "models_changed"
    assert store.bound_config(SIM_SERIAL) == ""
    session.command("fit_actuators", json.dumps({"jaw": AT_12V}))
    session.command("adopt")
    assert store.bound_config(SIM_SERIAL) == "mine"


def test_adopting_the_preset_of_another_arm_checks_its_own_servos(session, store):
    text = store.read_named_yaml("default")
    store.write_named_yaml("theirs", f"{text}fitted_actuators: {JAW_AT_7V4}\n")
    store.bind_adapter("ANOTHERARM", "theirs")
    store.activate("theirs")
    session.command("fit_actuators", JAW_AT_7V4)
    session.command("adopt")
    assert store.bound_config(SIM_SERIAL) == "theirs"


def test_an_unreadable_default_preset_does_not_stop_the_polling(session, store):
    store.write_named_yaml("default", "actuators: [")
    session.poll()
    assert session.status()["model_choices"] == {}


def test_the_leader_arm_has_no_model_to_choose(session, arm, store):
    store.assign_leader(SIM_SERIAL)
    session.command("start", "leader")
    session.command("capture_mid")
    for _ in range(4):
        session.command("accept_joint", "override")
    assert session.status()["model_choices"] == {}
    assert code_of(session, "fit_actuators", JAW_AT_7V4) == "unknown_actuator"
