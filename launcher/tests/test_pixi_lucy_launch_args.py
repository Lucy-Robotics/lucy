"""scripts/pixi_lucy_launch.py reads lucy.launch.py's backend:= and domain_id:= args."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def launcher():
    spec = importlib.util.spec_from_file_location(
        "pixi_lucy_launch", ROOT / "scripts" / "pixi_lucy_launch.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "args, sim",
    [
        (["backend:=gazebo", "headless:=true"], True),
        (["backend:=GAZEBO"], True),
        (["backend:=hardware"], False),
        (["rviz:=true"], False),
        (["backend:=gazebo", "backend:=emulator"], False),
    ],
)
def test_gazebo_requested_follows_backend(launcher, args, sim):
    assert launcher.gazebo_requested(args) is sim


@pytest.mark.parametrize(
    "args, fallback",
    [([], True), (["backend:=emulator"], True), (["backend:=hardware"], False)],
)
def test_no_joint_states_stand_in_on_real_hardware(launcher, monkeypatch, args, fallback):
    monkeypatch.setattr(launcher.os, "name", "nt")
    monkeypatch.delenv("LUCY_JOINT_STATE_FALLBACK", raising=False)
    assert launcher._joint_state_fallback_enabled(args) is fallback


def test_domain_id_arg_is_exported(launcher, monkeypatch):
    monkeypatch.setenv("ROS_DOMAIN_ID", "0")
    launcher.apply_domain_id(["backend:=gazebo", "domain_id:=7"])
    assert launcher.os.environ["ROS_DOMAIN_ID"] == "7"


def test_no_domain_id_arg_keeps_the_environment(launcher, monkeypatch):
    monkeypatch.setenv("ROS_DOMAIN_ID", "4")
    launcher.apply_domain_id(["backend:=gazebo"])
    assert launcher.os.environ["ROS_DOMAIN_ID"] == "4"
