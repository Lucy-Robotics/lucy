"""Choosing the servo models of the arm at the review step."""

from __future__ import annotations

import json

from lucy_config_generator import actuators
import pytest
from session_support import apply_all
from session_support import calibrate_all
from session_support import code_of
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
    assert session.status()["model_choices"] == {}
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


def test_models_are_only_chosen_at_the_review(session):
    assert code_of(session, "fit_actuators", JAW_AT_7V4) == "wrong_phase"


def test_the_leader_arm_has_no_model_to_choose(session, arm, store):
    store.assign_leader(SIM_SERIAL)
    session.command("start", "leader")
    session.command("capture_mid")
    for _ in range(4):
        session.command("accept_joint", "override")
    assert session.status()["model_choices"] == {}
    assert code_of(session, "fit_actuators", JAW_AT_7V4) == "unknown_actuator"
