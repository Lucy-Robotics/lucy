from __future__ import annotations

import os
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from lucy_config_generator.control_rate import normal_rate_hz
from lucy_config_generator.robot_paths import robot_description_paths
from lucy_config_store.seeding import prepare_config_dir
from lucy_config_store.store import ConfigStore
import rclpy

from .action_server import PipelineActionServer
from .config_services_node import ConfigServicesNode
from .fast_control_node import FastControlNode
from ..core.pipeline.models import PipelinePaths

FIRMWARES = Path("backends", "hardware", "firmwares")


def _robot_root(robot_package: str) -> Path:
    # lucyd builds the URDF from its workspace: the meshes must come from the same folder.
    # A robot written there needs no ROS package.
    workspace = Path(os.environ.get("LUCY_WORKSPACE") or Path.cwd())
    candidate = workspace / "modules" / "robots" / robot_package
    if candidate.is_dir():
        return candidate

    share_dir = Path(get_package_share_directory(robot_package))
    for p in share_dir.parents:
        if p.name == "install":
            src_candidate = p.parent / "modules" / "robots" / robot_package
            if src_candidate.is_dir():
                return src_candidate
    return share_dir


def _find_workspace_src(robot_root: Path) -> Path | None:
    """Return the modules/ folder, where firmware.source_dir resolves, if it is there."""
    modules = robot_root.parents[1]
    return modules if (modules / FIRMWARES / "host" / "Cargo.toml").is_file() else None


def _resolve_paths(robot_package: str, config_dir: str) -> PipelinePaths:
    robot_root = _robot_root(robot_package)

    cfg_dir = prepare_config_dir(robot_package, robot_root, config_dir)
    urdf_xacro, base_path = robot_description_paths(robot_root)

    return PipelinePaths(
        config_dir=cfg_dir,
        urdf_xacro=urdf_xacro,
        base_path=base_path,
        robot_root=robot_root,
        workspace_src=_find_workspace_src(robot_root),
    )


def open_store(paths: PipelinePaths) -> ConfigStore:
    return ConfigStore(paths.config_dir, defaults_dir=paths.defaults_dir)


def main() -> None:
    rclpy.init()

    bootstrap = rclpy.create_node("lucy_config_pipeline_bootstrap")
    bootstrap.declare_parameter("robot_package", "so_arm101_urdf")
    bootstrap.declare_parameter("config_dir", "")
    robot_package = (
        bootstrap.get_parameter("robot_package").get_parameter_value().string_value
    )
    config_dir = (
        bootstrap.get_parameter("config_dir").get_parameter_value().string_value
    )
    paths = _resolve_paths(robot_package, config_dir)
    bootstrap.destroy_node()

    store = open_store(paths)
    store.ensure_layout()

    services_node = ConfigServicesNode(
        robot_package=robot_package,
        config_store=store,
        urdf_xacro=paths.urdf_xacro,
        base_path=paths.base_path,
    )
    action_node = PipelineActionServer(paths=paths, config_store=store)
    nodes = [services_node, action_node]
    run_dir = os.environ.get("LUCY_RUN_DIR")
    if run_dir and normal_rate_hz(paths.robot_root):
        nodes.append(FastControlNode(run_dir=Path(run_dir), pipeline=action_node))

    # 12 threads: 1 for the action's _execute (which blocks for minutes during
    # build/flash and seconds during reload), 1 for the reload service-client
    # response callback that unblocks _execute, 1 for config/get, list, save,
    # activate and delete (mutually exclusive among themselves), 1 for the Fast
    # switch (which blocks while the stack restarts), and 8 for
    # mesh/get so the viewer's concurrent mesh fetches run in parallel instead
    # of queueing behind a single worker thread.
    executor = rclpy.executors.MultiThreadedExecutor(num_threads=12)
    for node in nodes:
        executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        executor.shutdown()
        for node in nodes:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
