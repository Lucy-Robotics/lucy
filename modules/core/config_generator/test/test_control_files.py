# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

from pathlib import Path
from pathlib import PureWindowsPath
import shutil

from lucy_config_generator import control_files
from lucy_config_generator import stamp as stamping
from lucy_config_generator.control_files import CONTROLLERS_YAML
from lucy_config_generator.control_files import ensure_control_files
from lucy_config_generator.data_dir import backend_dir_for
from lucy_config_generator.data_dir import hardware_dir
from lucy_config_generator.definition import generation_source
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.publish import PublishedFiles
from lucy_config_generator.publish import STAMP_FILE
from lucy_config_generator.root_blocks import set_root_block
from lucy_config_generator.schema import derive_ros2_node_name
from lucy_config_generator.servo_args import servo_args
from lucy_config_generator.testing.robot_package import folder_state
from lucy_config_generator.testing.robot_package import uncalibrated_definition
from lucy_config_generator.testing.robot_package import write_robot_package
import pytest
import yaml

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
PACKAGE = Path(control_files.__file__).parent
XACRO = "sim.xacro"


@pytest.fixture
def robot(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    return write_robot_package(tmp_path, _FIXTURES)


@pytest.fixture
def backend(tmp_path) -> Path:
    package = tmp_path / "lucy_sim"
    (package / "templates").mkdir(parents=True)
    (package / "generated.py").touch()
    shutil.copy(
        PACKAGE / "templates" / "ros2_control.xacro.j2",
        package / "templates" / f"{XACRO}.j2",
    )
    return package


@pytest.fixture
def ensure(backend):
    def ensure(config_dir: Path, root: Path) -> PublishedFiles:
        return ensure_control_files(
            generation_source(config_dir, root, root.name),
            config_dir,
            root,
            backend="sim",
            package_dir=backend,
            ros2_control_xacro=XACRO,
        )

    return ensure


def test_an_empty_cache_is_generated_from_an_uncalibrated_active_yaml(robot, ensure):
    config_dir, root = robot
    files = ensure(config_dir, root)
    assert files.folder == backend_dir_for(config_dir, "sim")
    assert (files.folder / XACRO).is_file()
    assert (files.folder / CONTROLLERS_YAML).is_file()
    assert (files.folder / STAMP_FILE).is_file()
    assert "limit_min" in (files.folder / XACRO).read_text(encoding="utf-8")


def test_the_generation_source_is_kept_in_the_cache(robot, ensure):
    config_dir, root = robot
    files = ensure(config_dir, root)
    source = generation_source(config_dir, root, root.name)
    assert files.source_yaml == backend_dir_for(config_dir, "sim") / "source.yaml"
    assert files.source_yaml.read_text(encoding="utf-8") == source


def test_a_meta_change_alone_does_not_regenerate(robot, ensure):
    config_dir, root = robot
    files = ensure(config_dir, root)
    before = (files.folder / XACRO).stat().st_mtime_ns
    active = config_dir / "active.yaml"
    active.write_text(
        set_root_block(active.read_text(encoding="utf-8"), "meta", {"name": "other"}),
        encoding="utf-8",
    )
    ensure(config_dir, root)
    assert (files.folder / XACRO).stat().st_mtime_ns == before


def test_an_edited_active_yaml_regenerates(robot, ensure):
    config_dir, root = robot
    files = ensure(config_dir, root)
    stamp = (files.folder / STAMP_FILE).read_text(encoding="utf-8")
    active = config_dir / "active.yaml"
    active.write_text(
        active.read_text(encoding="utf-8").replace(
            "update_rate: 100", "update_rate: 50"
        ),
        encoding="utf-8",
    )
    ensure(config_dir, root)
    assert (files.folder / STAMP_FILE).read_text(encoding="utf-8") != stamp


def test_edited_stock_limits_regenerate(robot, ensure):
    config_dir, root = robot
    _add_stock_limits(root)
    limits = ensure(config_dir, root).folder / "joint_limits.yaml"
    stock = root / "config" / "hardware" / "urdf_limits_stock.yaml"
    stock.write_text("joints:\n  joint_a: [-0.5, 0.5]\n", encoding="utf-8")
    ensure(config_dir, root)
    assert yaml.safe_load(limits.read_text(encoding="utf-8"))["joints"] == {
        "joint_a": [-0.5, 0.5]
    }


def test_a_deleted_cache_comes_back(robot, ensure):
    config_dir, root = robot
    ensure(config_dir, root)
    shutil.rmtree(backend_dir_for(config_dir, "sim"))
    assert not backend_dir_for(config_dir, "sim").exists()
    assert (ensure(config_dir, root).folder / CONTROLLERS_YAML).is_file()


def _tree(path: Path) -> list[Path]:
    return sorted(path.rglob("*")) if path.exists() else []


def test_generating_never_writes_the_truth_dir(robot, monkeypatch, tmp_path, ensure):
    _, root = robot
    data = tmp_path / "data"
    monkeypatch.setenv("LUCY_DATA_DIR", str(data))
    config_dir = hardware_dir("pkg")
    files = ensure(config_dir, root)
    assert (files.folder / XACRO).is_file()
    assert (files.folder / CONTROLLERS_YAML).is_file()
    assert files.folder.is_relative_to(tmp_path / "cache")
    assert not data.exists()


def test_a_stale_active_yaml_is_left_alone_and_the_definition_is_used(robot, ensure):
    config_dir, root = robot
    active = config_dir / "active.yaml"
    stale = active.read_text(encoding="utf-8").replace(
        "update_rate: 100", "update_rate: 7"
    )
    stale = set_root_block(stale, "definition", {"package": "pkg", "hash": "old"})
    active.write_text(stale, encoding="utf-8")
    files = ensure(config_dir, root)
    controllers = (files.folder / CONTROLLERS_YAML).read_text(encoding="utf-8")
    assert "update_rate: 100" in controllers
    assert "update_rate: 7" not in controllers
    assert active.read_text(encoding="utf-8") == stale
    assert _tree(config_dir) == [active]


def test_an_up_to_date_active_yaml_is_the_source(robot, ensure):
    config_dir, root = robot
    first = ensure(config_dir, root)
    stamp = (first.folder / STAMP_FILE).read_text(encoding="utf-8")
    active = config_dir / "active.yaml"
    active.write_text(
        active.read_text(encoding="utf-8").replace(
            "update_rate: 100", "update_rate: 50"
        ),
        encoding="utf-8",
    )
    ensure(config_dir, root)
    assert (first.folder / STAMP_FILE).read_text(encoding="utf-8") != stamp
    assert "update_rate: 50" in (first.folder / CONTROLLERS_YAML).read_text(
        encoding="utf-8"
    )


def test_activating_a_preset_with_other_servos_changes_what_the_bridge_gets(
    robot, ensure, install_actuators
):
    values = "stall_current_a: 2, no_load_current_a: 0.2, current_lsb_a: 0.01"
    install_actuators(
        "lucy_drivers",
        f"sts: {{variants: {{12v: {{stall_torque_nm: 3, {values}}}, "
        f"7v4: {{stall_torque_nm: 2, {values}}}}}}}",
    )
    config_dir, root = robot
    data = yaml.safe_load(uncalibrated_definition(_FIXTURES))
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
        source = ensure(config_dir, root).source_yaml
        [arg] = servo_args(source, node)
        torques.append(arg.split(",")[1])
    assert torques == ["stall_torque_nm=3", "stall_torque_nm=2", "stall_torque_nm=3"]


def _add_stock_limits(root: Path) -> None:
    path = root / "config" / "hardware" / "urdf_limits_stock.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("joints:\n  joint_a: [-1.0, 1.0]\n", encoding="utf-8")


@pytest.fixture
def package(monkeypatch, tmp_path) -> Path:
    copy = tmp_path / "copy" / "lucy_config_generator"
    shutil.copytree(PACKAGE, copy, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(stamping, "__file__", str(copy / "stamp.py"))
    return copy


@pytest.mark.parametrize(
    "name",
    [
        "generated.py",
        f"templates/{XACRO}.j2",
        "control_files.py",
        "publish.py",
        "templates/ros2_control.xacro.j2",
        "templates/ros2_control_joint.xacro.j2",
        "templates/controllers.yaml.j2",
        "generate.py",
        "uncalibrated.py",
    ],
)
def test_a_changed_generator_file_renders_again(robot, package, backend, ensure, name):
    config_dir, root = robot
    folder = ensure(config_dir, root).folder
    before = folder_state(folder)
    changed_file = (
        backend if name.startswith("generated") or XACRO in name else package
    ) / name
    with changed_file.open("a", encoding="utf-8") as changed:
        changed.write("\n")
    ensure(config_dir, root)
    assert folder_state(folder) != before


def test_the_stamp_tells_apart_files_of_the_same_name(robot):
    _, root = robot
    one, two = (root / "description" / name / "part.xacro" for name in "ab")
    for path, text in ((one, "<one/>"), (two, "<two/>")):
        path.parent.mkdir()
        path.write_text(text, encoding="utf-8")
    before = stamping.generation_stamp("", root)
    one.rename(root / "swap")
    two.rename(one)
    (root / "swap").rename(two)
    stamps = [before, stamping.generation_stamp("", root)]
    for path in (one, two):
        path.write_text("<changed/>", encoding="utf-8")
        stamps.append(stamping.generation_stamp("", root))
    assert len(set(stamps)) == len(stamps)


def test_another_urdf_of_the_same_folder_changes_the_stamp(robot):
    _, root = robot
    urdf = root / "description" / "urdf"
    other = urdf / "other.urdf.xacro"
    other.write_text("<robot/>", encoding="utf-8")
    before = stamping.generation_stamp("", root)
    (root / "config" / "control.launch.yaml").write_text(
        "urdf_path: description/urdf/other.urdf.xacro\n", encoding="utf-8"
    )
    assert stamping.generation_stamp("", root) != before


def test_two_config_folders_stay_separate(robot, tmp_path, ensure):
    config_dir, root = robot
    other = tmp_path / "other" / "hardware"
    other.mkdir(parents=True)
    active = (config_dir / "active.yaml").read_text(encoding="utf-8")
    (other / "active.yaml").write_text(
        active.replace("update_rate: 100", "update_rate: 50"), encoding="utf-8"
    )
    first, second = (ensure(d, root).folder for d in (config_dir, other))
    assert "update_rate: 100" in (first / "controllers.yaml").read_text("utf-8")
    assert "update_rate: 50" in (second / "controllers.yaml").read_text("utf-8")


def test_joint_limits_arg_has_no_backslash_for_the_xacro_python_expression(tmp_path):
    limits = PureWindowsPath(r"C:\Users\lucy\joint_limits.yaml")
    files = PublishedFiles(tmp_path, tmp_path / "source.yaml", limits, stamp="")
    assert files.joint_limits_args() == [
        "joint_limits_file:=C:/Users/lucy/joint_limits.yaml"
    ]
