# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Tell the Control Panel that a robot arm is plugged in by USB while a simulated one runs.

``usb_arm.py <robot_root>`` publishes ``{"arm": "follower" | "unknown" | "", "plugged_at": <s>}``
latched on ``/lucy/hardware/usb_arm`` each time it changes. The ports are listed, never
opened, so it needs no permission on them. The leader arm has the same adapter as the
follower: only the calibration bindings of the robot tell them apart.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Iterable, Sequence

from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_store.store import ConfigStore
from serial.tools import list_ports

TOPIC = "/lucy/hardware/usb_arm"
ADAPTER_USB_ID = (0x1A86, 0x55D3)
POLL_PERIOD_S = 1.0


class ArmWatch:
    def __init__(self, store: ConfigStore) -> None:
        self._store = store
        self._plugged: set[str] = set()
        self._plugged_at = 0.0

    def update(self, ports: Iterable, now: float) -> dict:
        plugged = {
            p.serial_number or p.device for p in ports if (p.vid, p.pid) == ADAPTER_USB_ID
        } - {self._store.leader_adapter()}
        if plugged - self._plugged:
            self._plugged_at = now
        self._plugged = plugged
        followers = {self._store.selected_adapter(), *self._store.bound_adapters()}
        arm = "follower" if plugged & followers else "unknown" if plugged else ""
        return {"arm": arm, "plugged_at": self._plugged_at}


def run(robot_root: Path) -> int:
    import rclpy
    from rclpy.executors import ExternalShutdownException
    from rclpy.node import Node
    from rclpy.qos import DurabilityPolicy
    from rclpy.qos import QoSProfile
    from std_msgs.msg import String

    store = ConfigStore(
        resolve_config_dir(robot_root.name), defaults_dir=robot_root / "config" / "hardware"
    )
    if not store.calibration_profile_yaml.is_file():
        print(f"{robot_root.name} is not an arm on a USB adapter: nothing to detect")
        return 0

    rclpy.init()
    node = Node("lucy_usb_arm")
    latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    publisher = node.create_publisher(String, TOPIC, latched)
    watch = ArmWatch(store)
    published = None

    def poll() -> None:
        nonlocal published
        state = watch.update(list_ports.comports(), time.time())
        if state != published:
            published = state
            publisher.publish(String(data=json.dumps(state)))

    node.create_timer(POLL_PERIOD_S, poll)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    parser.add_argument("robot_root", type=Path)
    return run(parser.parse_args(argv).robot_root)


if __name__ == "__main__":
    sys.exit(main())
