"""
Robot package selection for the web panel.

Publishes the active, installed and supported robot packages, the addons and
backends of the module catalog with the installed modules, asks the Lucy
launcher to restart the stack on another one or on another backend, exactly
like ticking it in the TUI, and relays the launcher's core readiness stage.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time

from ament_index_python.packages import get_packages_with_prefixes
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSHistoryPolicy
from rclpy.qos import QoSProfile
from rclpy.qos import QoSReliabilityPolicy
from std_msgs.msg import String

ROBOTS_TOPIC = "/lucy/robots"
MODULES_TOPIC = "/lucy/modules"
MANAGED_MODULE_TYPES = ("addon", "backend")
SELECT_TOPIC = "/lucy/select_robot"
SELECT_BACKEND_TOPIC = "/lucy/select_backend"
STOP_TOPIC = "/lucy/stop"
STACK_STATUS_TOPIC = "/lucy/stack_status"
STATUS_POLL_S = 0.5
STATUS_STALE_S = 15.0

_LATCHED_QOS = QoSProfile(
    history=QoSHistoryPolicy.KEEP_LAST,
    depth=1,
    reliability=QoSReliabilityPolicy.RELIABLE,
    durability=QoSDurabilityPolicy.TRANSIENT_LOCAL,
)


def installed_robot_packages() -> list[str]:
    """Return the built packages that look like Lucy robots."""
    found = []
    for pkg, prefix in get_packages_with_prefixes().items():
        share = Path(prefix) / "share" / pkg
        if (share / "config" / "control.launch.yaml").is_file() and (
            share / "description"
        ).is_dir():
            found.append(pkg)
    return sorted(found)


def catalog_modules(*module_types: str) -> list[dict]:
    root = os.environ.get("LUCY_ROOT") or os.environ.get("PIXI_PROJECT_ROOT")
    if not root:
        return []
    catalog = Path(root) / "installer" / "modules.json"
    try:
        modules = json.loads(catalog.read_text(encoding="utf-8"))["modules"]
        return [
            {
                "id": m["id"],
                "name": m.get("name", m["id"]),
                "module_type": m["module_type"],
                "description": m.get("description", ""),
            }
            for m in modules
            if m.get("module_type") in module_types
        ]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def supported_robot_modules() -> list[str]:
    return [m["id"] for m in catalog_modules("robot")]


def robot_names() -> dict[str, str]:
    return {m["id"]: m["name"] for m in catalog_modules("robot")}


def installed_modules() -> list[str]:
    root = os.environ.get("LUCY_ROOT") or os.environ.get("PIXI_PROJECT_ROOT")
    if not root:
        return []
    path = Path(root) / "installer" / "module_selection.py"
    try:
        spec = importlib.util.spec_from_file_location("lucy_module_selection", path)
        selection = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selection)
        return list(selection.selected(Path(root)))
    except Exception:
        return []


def _launcher_file(env: str, name: str) -> Path:
    override = os.environ.get(env)
    if override:
        return Path(override)
    uid = getattr(os, "getuid", lambda: 0)()
    return Path(tempfile.gettempdir()) / f"{name}.{uid}"


def select_request_file() -> Path:
    """Return the file the Lucy launcher watches for a robot change."""
    return _launcher_file("LUCY_SELECT_ROBOT_FILE", "lucy_select_robot")


def select_backend_file() -> Path:
    return _launcher_file("LUCY_SELECT_BACKEND_FILE", "lucy_select_backend")


def stop_request_file() -> Path:
    return _launcher_file("LUCY_STOP_FILE", "lucy_stop")


def stack_status_file() -> Path:
    """Return the file the Lucy launcher writes the core readiness stage to."""
    return _launcher_file("LUCY_STACK_STATUS_FILE", "lucy_stack_status")


class RobotSelectNode(Node):
    """Expose the robot list and forward a selection to the launcher."""

    def __init__(
        self, available: list[str] | None = None, supported: list[str] | None = None
    ) -> None:
        super().__init__("lucy_robot_select")
        self.declare_parameter("robot_package", "")
        self._active = str(self.get_parameter("robot_package").value)
        self._available = installed_robot_packages() if available is None else available
        self._robots_pub = self.create_publisher(String, ROBOTS_TOPIC, _LATCHED_QOS)
        self.create_subscription(String, SELECT_TOPIC, self._on_select, 10)
        self.create_subscription(
            String, SELECT_BACKEND_TOPIC, self._on_select_backend, 10
        )
        self.create_subscription(String, STOP_TOPIC, self._on_stop, 10)
        robots = {
            "active": self._active,
            "available": self._available,
            "supported": supported_robot_modules() if supported is None else supported,
            "names": robot_names(),
        }
        self._robots_msg = String(data=json.dumps(robots))
        self._robots_pub.publish(self._robots_msg)
        self._modules_pub = self.create_publisher(String, MODULES_TOPIC, _LATCHED_QOS)
        self._modules = catalog_modules(*MANAGED_MODULE_TYPES)
        modules = {"modules": self._modules, "installed": installed_modules()}
        self._modules_msg = String(data=json.dumps(modules))
        self._publish_modules()
        self._status_pub = self.create_publisher(
            String, STACK_STATUS_TOPIC, _LATCHED_QOS
        )
        self.create_timer(STATUS_POLL_S, self._republish)

    def _publish_modules(self) -> None:
        # A prebuilt Lucy has no catalog to manage: without a list, the panel hides its button
        if self._modules:
            self._modules_pub.publish(self._modules_msg)

    def _launcher_status(self) -> dict:
        path = stack_status_file()
        try:
            if time.time() - path.stat().st_mtime > STATUS_STALE_S:
                return {}
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _republish(self) -> None:
        # The web bridge subscribes VOLATILE when it cannot see this publisher yet
        self._robots_pub.publish(self._robots_msg)
        self._publish_modules()
        path = stack_status_file()
        try:
            if time.time() - path.stat().st_mtime > STATUS_STALE_S:
                return
            status = path.read_text(encoding="utf-8")
        except OSError:
            return
        if status:
            self._status_pub.publish(String(data=status))

    def _on_select(self, msg: String) -> None:
        robot = msg.data.strip()
        if robot not in self._available:
            self.get_logger().warning(f"ignoring unknown robot package {robot!r}")
            return
        if robot == self._active:
            return
        select_request_file().write_text(robot, encoding="utf-8")
        self.get_logger().info(f"asked the launcher to switch to {robot}")

    def _on_select_backend(self, msg: String) -> None:
        backend = msg.data.strip()
        status = self._launcher_status()
        if backend not in status.get("backends", []):
            self.get_logger().warning(f"ignoring unavailable backend {backend!r}")
            return
        if backend == status.get("backend"):
            return
        select_backend_file().write_text(backend, encoding="utf-8")
        self.get_logger().info(f"asked the launcher to switch to the {backend} backend")

    def _on_stop(self, _msg: String) -> None:
        stop_request_file().write_text("stop", encoding="utf-8")
        self.get_logger().info("asked the launcher to stop Lucy")


def main(args=None) -> None:
    rclpy.init(args=args)
    node = RobotSelectNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
