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
from lucy_mujoco.object_markers import object_markers
from lucy_mujoco.scene import COLLISION_GROUP
from lucy_mujoco.simulation import Simulation
from lucy_mujoco.stack import mark_as_simulated
import mujoco
import numpy as np
import pytest
from visualization_msgs.msg import Marker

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
    simulation.advance_to(1.0)
    assert simulation.model.ngeom > 1  # More than the floor.
    assert not simulation.data.warning.number.any()
    for group in simulation.groups:
        angles = simulation.servo_angles(group)
        assert angles == pytest.approx(group.default, abs=np.radians(2.5))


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
    robot = ET.fromstring(write_urdf("so_arm101_urdf"))
    robot.remove(robot.find("lucy_object"))
    simulation = Simulation(ET.tostring(robot, encoding="unicode"))
    (group,) = simulation.groups
    # The wrist folds so that the gripper stays clear of the floor.
    pose = {"Pitch": 23, "Elbow": 90, "Wrist_Pitch": -90}
    goal = np.radians([pose.get(name, 0) for name in group.joints])
    torque_on = np.ones(len(group.joints), dtype=bool)
    simulation.command(group, group.servo_angles(goal), torque_on)
    simulation.advance_to(3.0)
    angles = [simulation.data.joint(name).qpos[0] for name in group.joints]
    assert angles == pytest.approx(goal, abs=np.radians(3))


def mover(simulation, group):
    degrees_now = np.degrees(group.joint_angles(simulation.servo_angles(group)))
    pose = dict(zip(group.joints, degrees_now))

    def move(**degrees):
        start = np.radians([pose[name] for name in group.joints])
        pose.update(degrees)
        goal = np.radians([pose[name] for name in group.joints])
        torque_on = np.ones(len(group.joints), dtype=bool)
        for share in np.linspace(0, 1, 200):
            angles = start + (goal - start) * share
            simulation.command(group, group.servo_angles(angles), torque_on)
            simulation.advance_to(simulation.time_s + 0.005)
        simulation.advance_to(simulation.time_s + 0.5)

    return move


@pytest.mark.parametrize("limp_s", [0, 60])
def test_so_arm101_starts_around_its_cube_without_touching_it(write_urdf, limp_s):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    (group,) = simulation.groups
    cube = simulation.data.body("cube")
    start = cube.xpos.copy()
    pose = simulation.servo_angles(group)
    simulation.advance_to(limp_s)
    assert simulation.servo_angles(group) == pytest.approx(pose, abs=0.002)
    mover(simulation, group)()
    assert cube.xpos == pytest.approx(start, abs=0.0001)
    fingers_on_cube = {
        frozenset(simulation.model.geom_bodyid[contact.geom])
        for contact in simulation.data.contact
        if 0 not in simulation.model.geom_bodyid[contact.geom]
    }
    assert not fingers_on_cube
    assert np.abs(simulation.servo_loads(group)).max() < 0.3


@pytest.mark.parametrize("degrees", [40, -50])
def test_so_arm101_turns_with_a_finger_in_its_cube(write_urdf, degrees):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    (group,) = simulation.groups
    mover(simulation, group)(Rotation=degrees)
    simulation.advance_to(simulation.time_s + 2)
    angles = dict(zip(group.joints, group.joint_angles(simulation.servo_angles(group))))
    assert np.degrees(angles["Rotation"]) == pytest.approx(degrees, abs=2)


def test_so_arm101_holds_its_cube_from_inside_and_finds_it_again_at_its_start_pose(
    write_urdf,
):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    (group,) = simulation.groups
    jaw = group.joints.index("Jaw")
    cube = simulation.data.body("cube")
    start = cube.xpos.copy()
    home = np.degrees(group.joint_angles(simulation.servo_angles(group)))
    move = mover(simulation, group)
    for _ in range(5):
        move(Jaw=-10)
        assert simulation.servo_loads(group)[jaw] < -0.6
        move(Pitch=0)
        assert cube.xpos[2] > start[2] + 0.03
        move(Jaw=100)
        assert cube.xpos[2] == pytest.approx(start[2], abs=0.001)
        move(**dict(zip(group.joints, home)))
        for _ in range(200):
            simulation.advance_to(simulation.time_s + 0.01)
        assert cube.xpos == pytest.approx(start, abs=0.002)


def test_so_arm101_and_its_cube_return_wherever_they_are(write_urdf):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    (group,) = simulation.groups
    start = simulation.data.qpos.copy()
    home = group.joint_angles(simulation.servo_angles(group))
    cube = simulation.data.joint(simulation.model.body("cube").jntadr[0])
    torque_on = np.ones(len(home), dtype=bool)
    random = np.random.default_rng(3)

    def follow(goals):
        for goal in goals:
            simulation.command(group, group.servo_angles(goal), torque_on)
            simulation.advance_to(simulation.time_s + 0.005)

    for _ in range(12):
        away = home - random.uniform(0, 0.8, len(home))
        follow([away] * 200)
        cube.qpos[:3] = random.uniform([0.1, -0.1, 0.05], [0.3, 0.1, 0.2])
        cube.qpos[3:] = random.normal(size=4)
        follow([away] * 100)
        follow(home + (away - home) * 0.985**tick for tick in range(500))
        assert simulation.data.qpos == pytest.approx(start, abs=0.02)


def test_the_cube_of_so_arm101_is_drawn_from_its_mesh_at_the_size_of_its_box(write_urdf):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    model, data = simulation.model, simulation.data
    [marker] = object_markers(simulation)
    assert marker.type == Marker.MESH_RESOURCE
    assert Path(marker.mesh_resource.removeprefix("file://")).is_file()
    assert [marker.scale.x, marker.scale.y, marker.scale.z] == pytest.approx([0.05] * 3)
    cube = model.body("cube")
    drawn = model.geom(cube.geomadr[0] + cube.geomnum[0] - 1)
    mesh = model.mesh(drawn.dataid[0])
    start = mesh.vertadr[0]
    points = model.mesh_vert[start:start + mesh.vertnum[0]]
    points = points @ data.geom_xmat[drawn.id].reshape(3, 3).T
    points += data.geom_xpos[drawn.id] - data.body("cube").xpos
    points = points @ data.body("cube").xmat.reshape(3, 3)
    assert points.min(axis=0) == pytest.approx([-0.025] * 3, abs=1e-4)
    assert points.max(axis=0) == pytest.approx([0.025] * 3, abs=1e-4)


def test_two_objects_can_share_a_mesh(write_urdf):
    urdf = write_urdf("so_arm101_urdf")
    [cube] = ET.fromstring(urdf).findall("lucy_object")
    second = ET.tostring(ET.Element("lucy_object", cube.attrib | {
        "name": "second", "xyz": "1 0 0.05", "size": "0.1 0.1 0.1",
    }), encoding="unicode")
    two = object_markers(Simulation(urdf.replace("</robot>", f"{second}</robot>")))
    assert {marker.mesh_resource for marker in two} == {cube.get("mesh")}
    assert [marker.scale.x for marker in two] == pytest.approx([0.05, 0.1])


def test_the_fingers_of_so_arm101_touch_where_they_are_drawn(write_urdf):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    model, data = simulation.model, simulation.data
    data.joint("Jaw").qpos[0] = np.radians(12)
    data.joint(model.body("cube").jntadr[0]).qpos[0] = 1
    mujoco.mj_forward(model, data)
    gripper = data.body("gripper")
    axes = gripper.xmat.reshape(3, 3)

    def reach(group, height, side):
        groups = np.eye(6, dtype=np.uint8)[group]
        start = gripper.xpos + axes @ [0, 0.003, height]
        toward = axes @ [side, 0, 0]
        hit = np.zeros(1, dtype=np.int32)
        return mujoco.mj_ray(model, data, start, toward, groups, 1, -1, hit)

    for height in np.arange(-0.1, -0.05, 0.005):
        for side in (-1, 1):
            drawn, solid = (reach(group, height, side) for group in (1, COLLISION_GROUP))
            assert drawn > 0
            assert solid == pytest.approx(drawn, abs=0.001), (height, side)


def test_the_jaw_of_so_arm101_turns_its_cube_and_drops_it(write_urdf):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    (group,) = simulation.groups
    jaw = group.joints.index("Jaw")
    cube = simulation.data.body("cube")
    gripper = simulation.data.body("gripper")
    simulation.advance_to(3.0)
    move = mover(simulation, group)

    def place_in_the_gripper():
        return (cube.xpos - gripper.xpos) @ gripper.xmat.reshape(3, 3)

    move()
    assert abs(simulation.servo_loads(group)[jaw]) < 0.1
    move(Jaw=-10)
    move(Pitch=0)
    assert simulation.servo_loads(group)[jaw] < -0.4
    lifted = place_in_the_gripper()
    move(Rotation=90)
    simulation.advance_to(simulation.time_s + 60)
    assert place_in_the_gripper() == pytest.approx(lifted, abs=0.002)
    move(Jaw=60)
    assert cube.xpos[2] == pytest.approx(0.025, abs=0.001)


def test_the_jaw_of_so_arm101_grips_harder_as_its_goal_goes_past_the_contact(write_urdf):
    simulation = Simulation(write_urdf("so_arm101_urdf"))
    (group,) = simulation.groups
    jaw = group.joints.index("Jaw")
    simulation.advance_to(3.0)
    move = mover(simulation, group)
    move(Jaw=-10)
    contact = np.degrees(simulation.servo_angles(group)[jaw])

    def load_past_the_contact(degrees):
        move(Jaw=contact - degrees)
        return -simulation.servo_loads(group)[jaw]

    lightly, more, hard = (load_past_the_contact(degrees) for degrees in (1, 4, 10))
    assert 0.05 < lightly < more - 0.1 < hard - 0.3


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
