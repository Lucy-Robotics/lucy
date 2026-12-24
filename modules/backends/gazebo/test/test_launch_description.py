from pathlib import Path

from launch import LaunchContext
from launch.actions import ExecuteProcess
from launch.actions import IncludeLaunchDescription
from launch.actions import OpaqueFunction
from launch.actions import TimerAction
from launch_ros.actions import Node
from lucy_config_generator.generated_files import GeneratedFiles
from lucy_gazebo import launch_description as gl
import pytest


def _context(**configs: str) -> LaunchContext:
    context = LaunchContext()
    context.launch_configurations.update(configs)
    return context


def test_spawners_start_two_seconds_apart_broadcaster_first(tmp_path: Path):
    yaml_path = tmp_path / "controllers.yaml"
    yaml_path.write_text(
        "controller_manager:\n  ros__parameters:\n    update_rate: 100\n"
        "    arm_controller: {type: x}\n    joint_state_broadcaster: {type: y}\n",
        encoding="utf-8",
    )
    first, second = gl._spawner_actions_from_yaml(
        _context(controllers_yaml=str(yaml_path))
    )
    assert isinstance(first, Node)
    assert isinstance(second, TimerAction)
    assert second.period == 2.0


def _no_generation(monkeypatch, tmp_path: Path) -> None:
    generated = GeneratedFiles(
        ros2_control_dir=tmp_path / "generated",
        ros2_control_file="rc.xacro",
        controllers_yaml=tmp_path / "generated" / "controllers.yaml",
        joint_limits=None,
    )
    monkeypatch.setattr(gl, "_generated", lambda package, share: generated)
    monkeypatch.setattr(gl, "_hardware_dir", lambda package: tmp_path / "hardware")
    monkeypatch.setattr(gl, "_active_config", lambda package, share: {})


def _description(monkeypatch, tmp_path: Path, platform: str):
    share = tmp_path / "share"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(gl, "get_package_share_directory", lambda pkg: str(share / pkg))
    monkeypatch.setattr(gl, "gz_plugin_path", lambda package: "")
    monkeypatch.setattr(gl.sys, "platform", platform)
    _no_generation(monkeypatch, tmp_path)
    return gl.gazebo_launch_description(
        "robot", "robot.urdf.xacro", "rc.xacro", "robot"
    )


def _gazebo_actions(description, headless: str):
    gazebo = [e for e in description.entities if isinstance(e, OpaqueFunction)][-1]
    return gazebo.execute(_context(headless=headless))


def _gz_args(actions) -> str:
    include = next(a for a in actions if isinstance(a, IncludeLaunchDescription))
    return dict(include.launch_arguments)["gz_args"]


@pytest.mark.parametrize(
    "platform,headless,flags,gui",
    [
        ("linux", "true", "-s -r --headless-rendering", False),
        ("linux", "false", "-r", False),
        ("darwin", "false", "-s -r", True),
    ],
)
def test_gazebo_runs_server_only_when_headless_or_on_macos(
    monkeypatch, tmp_path, platform, headless, flags, gui
):
    actions = _gazebo_actions(_description(monkeypatch, tmp_path, platform), headless)
    world = str(tmp_path / "share" / "robot" / "worlds" / "default.sdf")
    assert _gz_args(actions) == f"{flags} {world}"
    timers = [a for a in actions if isinstance(a, TimerAction)]
    assert bool(timers) == gui
    if gui:
        assert isinstance(timers[0].actions[-1], ExecuteProcess)


def test_supervisor_autostarts_so_the_launcher_sees_ready(monkeypatch, tmp_path):
    nodes = []
    monkeypatch.setattr(gl, "Node", lambda **kwargs: nodes.append(kwargs) or Node(**kwargs))
    _description(monkeypatch, tmp_path, "linux")
    supervisor = next(n for n in nodes if n["package"] == "lucy_control_supervisor")
    assert supervisor["parameters"][0].get("autostart", True) is True


def test_delayed_gz_processes_set_gz_ip_again(monkeypatch, tmp_path):
    monkeypatch.delenv("GZ_IP", raising=False)
    description = _description(monkeypatch, tmp_path, "darwin")
    timers = [
        a
        for a in [*description.entities, *_gazebo_actions(description, "false")]
        if isinstance(a, TimerAction)
    ]
    assert len(timers) == 2
    for timer in timers:
        context = _context(headless="false")
        for action in timer.actions[0].execute(context):
            action.execute(context)
        assert context.environment["GZ_IP"] == "127.0.0.1"
        monkeypatch.delenv("GZ_IP")


def test_missing_ros_gz_sim_says_what_to_install(monkeypatch, tmp_path):
    def share(pkg):
        if pkg == "ros_gz_sim":
            raise LookupError(pkg)
        return str(tmp_path / pkg)

    monkeypatch.setattr(gl, "get_package_share_directory", share)
    _no_generation(monkeypatch, tmp_path)
    with pytest.raises(RuntimeError, match="ros-jazzy-ros-gz-sim"):
        gl.gazebo_launch_description("robot", "r.xacro", "rc.xacro", "robot")


def test_active_config_reads_the_config_dir_and_counts_broken_yaml_as_empty(
    tmp_path, monkeypatch
):
    hardware = tmp_path / "hardware"
    hardware.mkdir()
    monkeypatch.setattr(gl, "_hardware_dir", lambda package: hardware)
    share = str(tmp_path / "share")
    (hardware / "active.yaml").write_text("cameras: []\n", encoding="utf-8")
    assert gl._active_config("robot", share) == {"cameras": []}
    (hardware / "active.yaml").write_text("a: [\n", encoding="utf-8")
    assert gl._active_config("robot", share) == {}
    (hardware / "active.yaml").write_text("- 1\n", encoding="utf-8")
    assert gl._active_config("robot", share) == {}
