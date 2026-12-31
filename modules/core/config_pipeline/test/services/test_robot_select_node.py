import json
import os
from pathlib import Path
import shutil
import tomllib

from lucy_config_pipeline.ros import robot_select_node
from lucy_config_pipeline.ros.robot_select_node import catalog_modules
from lucy_config_pipeline.ros.robot_select_node import installed_modules
from lucy_config_pipeline.ros.robot_select_node import installed_robot_packages
from lucy_config_pipeline.ros.robot_select_node import RobotSelectNode
from lucy_config_pipeline.ros.robot_select_node import supported_robot_modules
import pytest
import rclpy
from std_msgs.msg import String


@pytest.fixture
def node(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_SELECT_ROBOT_FILE", str(tmp_path / "select"))
    monkeypatch.setenv("LUCY_SELECT_BACKEND_FILE", str(tmp_path / "backend"))
    monkeypatch.setenv("LUCY_STACK_STATUS_FILE", str(tmp_path / "status"))
    monkeypatch.setenv("LUCY_STOP_FILE", str(tmp_path / "stop"))
    rclpy.init()
    n = RobotSelectNode(available=["inmoov_urdf", "so_arm101_urdf"])
    yield n
    n.destroy_node()
    rclpy.shutdown()


def test_installed_robot_switch_is_forwarded_to_the_launcher(node, tmp_path):
    node._on_select(String(data="so_arm101_urdf"))
    assert (tmp_path / "select").read_text() == "so_arm101_urdf"


def test_unknown_or_active_robot_is_ignored(node, tmp_path):
    node._active = "inmoov_urdf"
    node._on_select(String(data="../../etc"))
    node._on_select(String(data="inmoov_urdf"))
    assert not (tmp_path / "select").exists()


def test_robot_list_is_published(node):
    received = []
    sub = node.create_subscription(
        String,
        "/lucy/robots",
        lambda m: received.append(m.data),
        node._robots_pub.qos_profile,
    )
    for _ in range(20):
        rclpy.spin_once(node, timeout_sec=0.05)
        if received:
            break
    node.destroy_subscription(sub)
    assert json.loads(received[0])["available"] == ["inmoov_urdf", "so_arm101_urdf"]


def test_robots_and_stack_status_are_republished_for_late_subscribers(node, tmp_path):
    robots, status = [], []
    node._robots_pub.publish = lambda m: robots.append(m.data)
    node._status_pub.publish = lambda m: status.append(m.data)
    node._republish()
    (tmp_path / "status").write_text('{"ready": false, "index": 6}')
    node._republish()
    node._republish()
    assert status == ['{"ready": false, "index": 6}'] * 2
    assert len(robots) == 3
    assert json.loads(robots[0])["available"] == ["inmoov_urdf", "so_arm101_urdf"]


def test_an_empty_stack_status_file_is_not_relayed(node, tmp_path):
    status = []
    node._status_pub.publish = lambda m: status.append(m.data)
    (tmp_path / "status").write_text("")
    node._republish()
    assert status == []


def test_a_stack_status_file_left_by_a_dead_launcher_is_not_relayed(node, tmp_path):
    status = []
    node._status_pub.publish = lambda m: status.append(m.data)
    path = tmp_path / "status"
    path.write_text('{"ready": false, "index": 2}')
    old = path.stat().st_mtime - 60
    os.utime(path, (old, old))
    node._republish()
    assert status == []


def test_a_robot_is_a_package_with_its_launch_paths_and_a_description(
    tmp_path, monkeypatch
):
    for package, folders in {
        "arm_urdf": ("config", "description"),
        "camera": ("config",),
        "meshes": ("description",),
    }.items():
        for folder in folders:
            (tmp_path / "share" / package / folder).mkdir(parents=True)
        if "config" in folders:
            config = tmp_path / "share" / package / "config" / "control.launch.yaml"
            config.write_text("bridge: host\n")
    packages = dict.fromkeys(["arm_urdf", "camera", "meshes"], str(tmp_path))
    monkeypatch.setattr(
        robot_select_node, "get_packages_with_prefixes", lambda: packages
    )
    assert installed_robot_packages() == ["arm_urdf"]


def test_supported_robots_come_from_the_catalog(tmp_path, monkeypatch):
    (tmp_path / "installer").mkdir()
    modules = [
        {"id": "core", "module_type": "core"},
        {"id": "inmoov_urdf", "module_type": "robot"},
        {"id": "so_arm101_urdf", "module_type": "robot"},
    ]
    (tmp_path / "installer" / "modules.json").write_text(
        json.dumps({"modules": modules})
    )
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    assert supported_robot_modules() == ["inmoov_urdf", "so_arm101_urdf"]


def test_robot_names_come_from_the_catalog_and_are_published(tmp_path, monkeypatch):
    (tmp_path / "installer").mkdir()
    modules = [
        {"id": "poses", "name": "Poses", "module_type": "addon"},
        {"id": "marty_urdf", "name": "Marty", "module_type": "robot"},
        {"id": "old_urdf", "module_type": "robot"},
    ]
    (tmp_path / "installer" / "modules.json").write_text(
        json.dumps({"modules": modules})
    )
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    rclpy.init()
    n = RobotSelectNode(available=["marty_urdf"])
    robots = json.loads(n._robots_msg.data)
    n.destroy_node()
    rclpy.shutdown()
    assert robots["names"] == {"marty_urdf": "Marty", "old_urdf": "old_urdf"}


def test_no_catalog_means_no_supported_robot(tmp_path, monkeypatch):
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    assert supported_robot_modules() == []
    monkeypatch.delenv("PIXI_PROJECT_ROOT")
    assert supported_robot_modules() == []


def test_supported_robots_are_published_beside_the_installed_ones(tmp_path):
    rclpy.init()
    n = RobotSelectNode(available=["marty_urdf"], supported=["inmoov_urdf"])
    robots = json.loads(n._robots_msg.data)
    n.destroy_node()
    rclpy.shutdown()
    assert robots["available"] == ["marty_urdf"]
    assert robots["supported"] == ["inmoov_urdf"]


def test_installed_backend_switch_is_forwarded_to_the_launcher(node, tmp_path):
    (tmp_path / "status").write_text(
        json.dumps({"backend": "emulator", "backends": ["emulator", "hardware"]})
    )
    node._on_select_backend(String(data="hardware"))
    assert (tmp_path / "backend").read_text() == "hardware"


def test_unknown_active_or_unannounced_backend_is_ignored(node, tmp_path):
    node._on_select_backend(String(data="emulator"))
    (tmp_path / "status").write_text(
        json.dumps({"backend": "emulator", "backends": ["emulator", "hardware"]})
    )
    node._on_select_backend(String(data="gazebo"))
    node._on_select_backend(String(data="emulator"))
    assert not (tmp_path / "backend").exists()


def test_a_stop_from_the_panel_is_forwarded_to_the_launcher(node, tmp_path):
    node._on_stop(String(data=""))
    assert (tmp_path / "stop").exists()


@pytest.mark.parametrize(
    "topic, access",
    [
        (robot_select_node.ROBOTS_TOPIC, "subscribe"),
        (robot_select_node.STACK_STATUS_TOPIC, "subscribe"),
        (robot_select_node.MODULES_TOPIC, "subscribe"),
        (robot_select_node.SELECT_TOPIC, "publish"),
        (robot_select_node.SELECT_BACKEND_TOPIC, "publish"),
        (robot_select_node.STOP_TOPIC, "publish"),
    ],
)
def test_the_api_lets_the_panel_reach_every_topic_of_the_node(topic, access):
    manifest = Path(__file__).parents[3] / "module.toml"
    topics = tomllib.loads(manifest.read_text())["api"]["topic"]
    assert {"name": topic, "type": "std_msgs/msg/String", "access": access} in topics


def _clone(tmp_path, picks):
    selection = next(
        p / "installer" / "module_selection.py"
        for p in Path(__file__).resolve().parents
        if (p / "installer" / "module_selection.py").is_file()
    )
    (tmp_path / "installer").mkdir()
    shutil.copy(selection, tmp_path / "installer")
    (tmp_path / "pixi.toml").write_text("")
    modules = [
        {"id": "core", "module_type": "core", "requires": []},
        {"id": "gazebo", "module_type": "backend", "requires": ["core"]},
        {"id": "poses", "module_type": "addon", "requires": ["core"]},
        {"id": "cli", "module_type": "addon", "description": "CLI", "requires": []},
    ]
    (tmp_path / "installer" / "modules.json").write_text(
        json.dumps({"modules": modules})
    )
    if picks is not None:
        (tmp_path / ".lucy").mkdir()
        (tmp_path / ".lucy" / "config.json").write_text(json.dumps({"modules": picks}))


def test_installed_modules_are_the_picks_and_what_they_need(tmp_path, monkeypatch):
    _clone(tmp_path, ["poses"])
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    assert installed_modules() == ["core", "poses"]
    assert catalog_modules("addon", "backend") == [
        {"id": "gazebo", "name": "gazebo", "module_type": "backend", "description": ""},
        {"id": "poses", "name": "poses", "module_type": "addon", "description": ""},
        {"id": "cli", "name": "cli", "module_type": "addon", "description": "CLI"},
    ]


def test_a_clone_without_saved_picks_has_every_module(tmp_path, monkeypatch):
    _clone(tmp_path, None)
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    assert installed_modules() == ["core", "gazebo", "poses", "cli"]


def test_no_clone_or_a_broken_selection_means_no_installed_module(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    assert installed_modules() == []
    monkeypatch.delenv("PIXI_PROJECT_ROOT")
    assert installed_modules() == []
    _clone(tmp_path, ["poses"])
    (tmp_path / ".lucy" / "config.json").write_text("[]")
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    assert installed_modules() == []


@pytest.mark.parametrize("is_clone", [True, False])
def test_only_a_clone_publishes_its_modules(tmp_path, monkeypatch, is_clone):
    if is_clone:
        _clone(tmp_path, ["poses"])
    monkeypatch.setenv("PIXI_PROJECT_ROOT", str(tmp_path))
    rclpy.init()
    node = RobotSelectNode(available=[])
    sent = []
    node._modules_pub.publish = lambda m: sent.append(json.loads(m.data)["installed"])
    node._republish()
    node.destroy_node()
    rclpy.shutdown()
    assert sent == ([["core", "poses"]] if is_clone else [])
