# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

from pathlib import Path
import shutil

from lucy_config_generator import ensure
from lucy_config_generator.data_dir import generated_dir_for
from lucy_config_generator.data_dir import hardware_dir
from lucy_config_generator.definition import generation_source
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.ensure import STAMP_FILE
from lucy_config_generator.generated_files import generated_files
from lucy_config_generator.physical_limits import PHYSICAL_LIMIT_KEYS
from lucy_config_generator.root_blocks import set_root_block
from lucy_config_generator.schema import derive_ros2_node_name
from lucy_config_generator.servo_args import servo_args
import pytest
import yaml

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _definition() -> str:
    data = yaml.safe_load((_FIXTURES / "test_mapping.yaml").read_text(encoding="utf-8"))
    for actuator in data["actuators"]:
        for key in PHYSICAL_LIMIT_KEYS:
            actuator.pop(key, None)
    return yaml.safe_dump(data, sort_keys=False)


@pytest.fixture
def robot(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    root = tmp_path / "pkg"
    (root / "description" / "urdf").mkdir(parents=True)
    shutil.copy(
        _FIXTURES / "test_robot.urdf.xacro",
        root / "description" / "urdf" / "robot.urdf.xacro",
    )
    (root / "config").mkdir()
    (root / "config" / "robot_definition.yaml").write_text(
        _definition(), encoding="utf-8"
    )
    config_dir = tmp_path / "hardware"
    config_dir.mkdir()
    (config_dir / "active.yaml").write_text(
        set_root_block(seeded_text("pkg", _definition()), "meta", {"name": "default"}),
        encoding="utf-8",
    )
    return config_dir, root


def test_an_empty_cache_is_generated_from_an_uncalibrated_active_yaml(robot):
    config_dir, root = robot
    files = ensure_generated(config_dir, root)
    assert files.ros2_control_dir == generated_dir_for(config_dir)
    assert files.ros2_control_xacro.is_file()
    assert files.controllers_yaml.is_file()
    assert (files.ros2_control_dir / STAMP_FILE).is_file()
    assert "limit_min" in files.ros2_control_xacro.read_text(encoding="utf-8")


def test_the_generation_source_is_kept_in_the_cache(robot):
    config_dir, root = robot
    files = ensure_generated(config_dir, root)
    source = generation_source(config_dir, root, root.name)
    assert files.source_yaml == generated_dir_for(config_dir) / "source.yaml"
    assert files.source_yaml.read_text(encoding="utf-8") == source


def test_the_generated_names_are_known_before_active_yaml_exists(robot):
    config_dir, root = robot
    (config_dir / "active.yaml").unlink()
    definition = root / "config" / "robot_definition.yaml"
    names = {"ros2_control_xacro": "arm_ros2_control.xacro"}
    definition.write_text(
        set_root_block(_definition(), "generated_files", names), encoding="utf-8"
    )
    files = ensure_generated(config_dir, root)
    assert files.ros2_control_file == "arm_ros2_control.xacro"
    assert generated_files(config_dir) == files


def test_a_deleted_source_is_written_again(robot):
    config_dir, root = robot
    files = ensure_generated(config_dir, root)
    files.source_yaml.unlink()
    assert ensure_generated(config_dir, root).source_yaml.is_file()


def test_nothing_is_regenerated_while_inputs_hold(robot):
    config_dir, root = robot
    files = ensure_generated(config_dir, root)
    before = files.ros2_control_xacro.stat().st_mtime_ns
    ensure_generated(config_dir, root)
    assert files.ros2_control_xacro.stat().st_mtime_ns == before


def test_a_meta_change_alone_does_not_regenerate(robot):
    config_dir, root = robot
    files = ensure_generated(config_dir, root)
    before = files.ros2_control_xacro.stat().st_mtime_ns
    active = config_dir / "active.yaml"
    active.write_text(
        set_root_block(active.read_text(encoding="utf-8"), "meta", {"name": "other"}),
        encoding="utf-8",
    )
    ensure_generated(config_dir, root)
    assert files.ros2_control_xacro.stat().st_mtime_ns == before


def test_an_edited_active_yaml_regenerates(robot):
    config_dir, root = robot
    files = ensure_generated(config_dir, root)
    stamp = (files.ros2_control_dir / STAMP_FILE).read_text(encoding="utf-8")
    active = config_dir / "active.yaml"
    active.write_text(
        active.read_text(encoding="utf-8").replace(
            "update_rate: 100", "update_rate: 50"
        ),
        encoding="utf-8",
    )
    ensure_generated(config_dir, root)
    assert (files.ros2_control_dir / STAMP_FILE).read_text(encoding="utf-8") != stamp


@pytest.mark.parametrize(
    "name",
    [
        "controller_names.py",
        "generate.py",
        "limits.py",
        "rendering.py",
        "ros2_control.py",
        "uncalibrated.py",
        "v1_hardware.py",
        "templates/ros2_control_joint.xacro.j2",
    ],
)
def test_an_updated_generator_changes_the_stamp(robot, monkeypatch, tmp_path, name):
    _, root = robot
    package = tmp_path / "lucy_config_generator"
    shutil.copytree(Path(ensure.__file__).parent, package)
    monkeypatch.setattr(ensure, "__file__", str(package / "ensure.py"))
    before = ensure.generation_stamp("", root, root / "description")
    with (package / name).open("a", encoding="utf-8") as module:
        module.write("\n")
    assert ensure.generation_stamp("", root, root / "description") != before


def test_a_deleted_cache_comes_back(robot):
    config_dir, root = robot
    ensure_generated(config_dir, root)
    shutil.rmtree(generated_dir_for(config_dir))
    assert not generated_dir_for(config_dir).exists()
    assert ensure_generated(config_dir, root).controllers_yaml.is_file()


def test_a_deleted_output_is_generated_again(robot):
    config_dir, root = robot
    files = ensure_generated(config_dir, root)
    files.controllers_yaml.unlink()
    assert ensure_generated(config_dir, root).controllers_yaml.is_file()


def _tree(path: Path) -> list[Path]:
    return sorted(path.rglob("*")) if path.exists() else []


def test_ensure_generated_never_writes_the_truth_dir(robot, monkeypatch, tmp_path):
    _, root = robot
    data = tmp_path / "data"
    monkeypatch.setenv("LUCY_DATA_DIR", str(data))
    config_dir = hardware_dir("pkg")
    files = ensure_generated(config_dir, root)
    assert files.ros2_control_xacro.is_file()
    assert files.controllers_yaml.is_file()
    assert files.ros2_control_dir.is_relative_to(tmp_path / "cache")
    assert not data.exists()


def test_a_stale_active_yaml_is_left_alone_and_the_definition_is_used(robot):
    config_dir, root = robot
    active = config_dir / "active.yaml"
    stale = active.read_text(encoding="utf-8").replace(
        "update_rate: 100", "update_rate: 7"
    )
    stale = set_root_block(stale, "definition", {"package": "pkg", "hash": "old"})
    active.write_text(stale, encoding="utf-8")
    files = ensure_generated(config_dir, root)
    controllers = files.controllers_yaml.read_text(encoding="utf-8")
    assert "update_rate: 100" in controllers
    assert "update_rate: 7" not in controllers
    assert active.read_text(encoding="utf-8") == stale
    assert _tree(config_dir) == [active]


def test_an_up_to_date_active_yaml_is_the_source(robot):
    config_dir, root = robot
    first = ensure_generated(config_dir, root)
    stamp = (first.ros2_control_dir / STAMP_FILE).read_text(encoding="utf-8")
    active = config_dir / "active.yaml"
    active.write_text(
        active.read_text(encoding="utf-8").replace(
            "update_rate: 100", "update_rate: 50"
        ),
        encoding="utf-8",
    )
    ensure_generated(config_dir, root)
    assert (first.ros2_control_dir / STAMP_FILE).read_text(encoding="utf-8") != stamp
    assert "update_rate: 50" in first.controllers_yaml.read_text(encoding="utf-8")


def test_activating_a_preset_with_other_servos_changes_what_the_bridge_gets(
    robot, install_actuators
):
    values = "stall_current_a: 2, no_load_current_a: 0.2, current_lsb_a: 0.01"
    install_actuators(
        "lucy_drivers",
        f"sts: {{variants: {{12v: {{stall_torque_nm: 3, {values}}}, "
        f"7v4: {{stall_torque_nm: 2, {values}}}}}}}",
    )
    config_dir, root = robot
    data = yaml.safe_load(_definition())
    servo = data["actuators"][0]
    servo["model"] = "sts/12v"
    definition = yaml.safe_dump(data, sort_keys=False)
    (root / "config" / "robot_definition.yaml").write_text(definition, encoding="utf-8")
    at_12v = seeded_text("pkg", definition)
    at_7v4 = set_root_block(at_12v, "fitted_actuators", {servo["id"]: "sts/7v4"})
    node = derive_ros2_node_name(servo["board"])

    torques = []
    for preset in (at_12v, at_7v4, at_12v):
        (config_dir / "active.yaml").write_text(preset, encoding="utf-8")
        source = ensure_generated(config_dir, root).source_yaml
        [arg] = servo_args(source, node)
        torques.append(arg.split(",")[1])
    assert torques == ["stall_torque_nm=3", "stall_torque_nm=2", "stall_torque_nm=3"]
