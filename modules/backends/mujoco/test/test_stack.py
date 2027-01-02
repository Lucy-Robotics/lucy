# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import os
from pathlib import Path
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET

from lucy_config_generator.testing.control_backend import robot_config
from lucy_config_generator.testing.control_backend import run_stack
from lucy_config_generator.testing.control_backend import write_text
from lucy_config_generator.testing.user_folders import isolated_user_folders
from lucy_mujoco import stack
from lucy_mujoco.simulation import Simulation
from lucy_mujoco.stack import mark_as_simulated
import mujoco
import numpy as np
import pytest

MODULE = Path(__file__).resolve().parents[1]
ROBOTS = MODULE.parents[1] / "robots"
EXAMPLE = MODULE.parents[2] / "installer/examples/robot"
SO_ARM101 = ROBOTS / "so_arm101_urdf"


@pytest.fixture(scope="module")
def write_urdf(tmp_path_factory):
    """Run the unit of module.toml that writes the URDF, as lucyd does."""
    cache = tmp_path_factory.mktemp("cache")

    def write(robot: str) -> str:
        run_dir = tmp_path_factory.mktemp(Path(robot).name)
        units = tomllib.loads((MODULE / "module.toml").read_text(encoding="utf-8"))
        _python, *arguments = (
            argument.replace("%w/modules/robots/%1", str(ROBOTS / robot)).replace(
                "%t/%i", str(run_dir)
            )
            for argument in units["units"]["urdf@"]["exec"]
        )
        # Not the calibration of whoever runs the tests.
        env = {
            **os.environ,
            "LUCY_CACHE_DIR": str(cache),
            "LUCY_DATA_DIR": str(run_dir / "data"),
        }
        subprocess.run([sys.executable, *arguments], check=True, env=env)
        return (run_dir / "robot.urdf").read_text(encoding="utf-8")

    return write


@pytest.fixture
def run_so_arm101(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "ensure_sim_meshes", lambda *_args: None)

    def run(edit) -> int:
        config = write_text(tmp_path / "given.yaml", robot_config(SO_ARM101, edit))
        return run_stack(stack.main, SO_ARM101, tmp_path / "run", "--config", config)

    with isolated_user_folders(tmp_path, monkeypatch):
        yield run


@pytest.mark.parametrize(
    "robot",
    [*sorted(file.parent for file in ROBOTS.glob("*/package.xml")), EXAMPLE],
    ids=lambda robot: robot.name,
)
def test_every_robot_is_shown_and_stands_still(robot, write_urdf):
    simulation = Simulation(write_urdf(str(robot)))
    for group in simulation.groups:
        simulation.command(group, group.default, np.ones(len(group.joints), dtype=bool))
    simulation.advance_to(0.5)
    assert simulation.model.ngeom > 1  # More than the floor.
    assert not simulation.data.warning.number.any()
    for group in simulation.groups:
        angles = simulation.servo_angles(group)
        assert angles == pytest.approx(group.default, abs=np.radians(1))


@pytest.mark.parametrize(
    "robot", sorted(file.parent.name for file in ROBOTS.glob("*/package.xml"))
)
def test_only_a_robot_with_a_scene_has_a_free_base(robot, write_urdf):
    model = Simulation(write_urdf(robot)).model
    has_scene = (ROBOTS / robot / "mujoco/scene.xml").is_file()
    assert has_scene == (robot == "unitree_g1_urdf")
    assert (mujoco.mjtJoint.mjJNT_FREE in model.jnt_type) == has_scene
    assert (model.ntendon > 0) == has_scene


def test_unitree_g1_hangs_from_its_stand_with_its_feet_off_the_floor(write_urdf):
    simulation = Simulation(write_urdf("unitree_g1_urdf"))
    model, data = simulation.model, simulation.data
    simulation.advance_to(15.0)
    assert np.abs(data.qvel).max() < 0.05
    assert data.body("base_link").xpos[2] == pytest.approx(0.1, abs=0.03)
    bodies = model.geom_bodyid[data.contact.geom].flat
    touching = {model.body(body).name for body in bodies}
    assert touching.isdisjoint({"world", "scene/stand"})
    assert not data.warning.number.any()
    straps = data.ten_length - model.tendon_range[:, 1]
    assert straps == pytest.approx([0, 0], abs=0.01)


def test_the_stack_outlives_the_torque_gate_which_leaves_a_robot_without_motors():
    units = tomllib.loads((MODULE / "module.toml").read_text(encoding="utf-8"))["units"]
    assert "mujoco.torque@%i" in units["stack@"]["wants"]
    assert "mujoco.torque@%i" not in units["stack@"]["requires"]


def test_the_urdf_tells_the_panel_that_the_robot_is_simulated(write_urdf):
    robot = ET.fromstring(write_urdf("so_arm101_urdf"))
    assert robot.find("mujoco") is not None
    [capabilities] = robot.findall("lucy_capabilities")
    assert capabilities.attrib == {"effort_feedback": "true", "simulated": "true"}
    assert robot.find("link[@name='world']") is None


def test_a_robot_that_declares_no_capability_is_marked_as_simulated_too(tmp_path):
    urdf = tmp_path / "robot.urdf"
    urdf.write_text('<robot name="arm"/>', encoding="utf-8")
    mark_as_simulated(urdf, tmp_path)
    capabilities = ET.parse(urdf).find("lucy_capabilities")
    assert capabilities.attrib == {"simulated": "true"}


def test_a_given_configuration_is_the_one_simulated(run_so_arm101, tmp_path):
    def change_rate(data):
        data["controller_manager"].update(update_rate=37)

    assert run_so_arm101(change_rate) == 0
    controllers = (tmp_path / "run/controllers.yaml").read_text(encoding="utf-8")
    assert "update_rate: 37" in controllers
    source = (tmp_path / "run/source.yaml").read_bytes()
    assert source == (tmp_path / "given.yaml").read_bytes()


def test_the_simulation_runs_without_the_hardware_module(tmp_path):
    code = (
        "import sys; sys.modules['lucy_hardware'] = None; "
        "from lucy_mujoco.stack import main; sys.exit(main(sys.argv[1:]))"
    )
    command = [sys.executable, "-c", code, str(SO_ARM101), str(tmp_path / "run")]
    env = {
        **os.environ,
        "LUCY_CACHE_DIR": str(tmp_path / "cache"),
        "LUCY_DATA_DIR": str(tmp_path / "data"),
    }
    subprocess.run(command, check=True, env=env)
    assert "LucySystemHardware" in (tmp_path / "run/robot.urdf").read_text("utf-8")


def test_a_failure_keeps_the_files_the_simulation_runs_on(
    run_so_arm101, tmp_path, monkeypatch, capsys
):
    def files():
        return {path.name: path.read_bytes() for path in (tmp_path / "run").iterdir()}

    def fail(*_args):
        raise RuntimeError("no physics")

    assert run_so_arm101(lambda data: None) == 0
    before = files()
    monkeypatch.setattr(stack, "self_collide_tags", fail)
    assert run_so_arm101(lambda data: None) == 1
    assert "error: no physics" in capsys.readouterr().err
    assert files() == before


def test_the_shoulders_of_inmoov_i2_reach_their_limits(write_urdf):
    simulation = Simulation(write_urdf("inmoov_i2_urdf"))
    shoulders = ("left_shoulder_y_joint", "right_shoulder_y_joint")
    limits = [simulation.model.joint(name).range[1] for name in shoulders]
    for group in simulation.groups:
        goal = group.joint_angles(group.default)
        for name, limit in zip(shoulders, limits):
            if name in group.joints:
                goal[group.joints.index(name)] = limit
        torque_on = np.ones(len(group.joints), dtype=bool)
        simulation.command(group, group.servo_angles(goal), torque_on)
    simulation.advance_to(3.0)
    angles = [simulation.data.joint(name).qpos[0] for name in shoulders]
    assert angles == pytest.approx(limits, abs=np.radians(2))


def test_the_lower_arm_of_so_arm101_crosses_its_shoulder_as_in_gazebo(write_urdf):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    (group,) = simulation.groups
    # The wrist folds so that the gripper stays clear of the floor.
    pose = {"Pitch": 23, "Elbow": 90, "Wrist_Pitch": -90}
    goal = np.radians([pose.get(name, 0) for name in group.joints])
    torque_on = np.ones(len(group.joints), dtype=bool)
    simulation.command(group, group.servo_angles(goal), torque_on)
    simulation.advance_to(3.0)
    angles = [simulation.data.joint(name).qpos[0] for name in group.joints]
    assert angles == pytest.approx(goal, abs=np.radians(1))


def test_the_window_draws_the_visuals_of_inmoov_i2_and_not_its_collisions(write_urdf):
    urdf = write_urdf("inmoov_i2_urdf")
    model = Simulation(urdf).model
    drawn_by_default = model.geom_group < 3
    of_the_robot = model.geom_bodyid > 0  # Leaves the floor out.
    drawn = np.flatnonzero(drawn_by_default & of_the_robot)
    assert not model.geom_contype[drawn].any()
    links = [model.body(model.geom_bodyid[geom]).name for geom in drawn]
    assert sorted(links) == sorted(
        link.get("name")
        for link in ET.fromstring(urdf).iterfind("link")
        for _ in link.iterfind("visual")
    )
