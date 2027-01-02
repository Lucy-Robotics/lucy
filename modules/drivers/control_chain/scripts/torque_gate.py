# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Torque gate of the hardware backend, for a lucyd unit.

``torque_gate.py <controllers.yaml> <ready_port>``: Control Robot ON (a client holds the control
lock, published latched on ``/lucy/active_client``) writes 1.0 on every joint of each
``torque_enable`` forward controller, OFF writes 0.0. Torque is off until a client
takes control. The registry republishes the lock every second: the commands are only
published when Control Robot turns ON or OFF and each time a controller (re)starts
listening, so a respawned controller gets the current state.

A lock already held when the gate starts (latched, e.g. after a stack restart on a config
reload) does not turn torque on: the gate warns once and waits for a fresh OFF then ON, so
a restarted ros2_control never gets torque before the operator asks again. This also holds
when only the gate respawns (on-failure, or ``lucyctl restart hardware.torque@<instance>``)
while control is held: it writes 0.0, the arm goes limp and needs OFF then ON. This fails safe.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import socket
import sys
import time
from typing import Callable, Sequence

ACTIVE_CLIENT_TOPIC = "/lucy/active_client"
POLL_PERIOD_S = 0.5
LOCK_TIMEOUT_S = 3.0


def torque_values(enabled: bool, joint_count: int) -> list[float]:
    """Return one ``torque_enable`` command per joint: 1.0 when Control Robot is ON."""
    return [1.0 if enabled else 0.0] * joint_count


class TorqueGate:
    """Decide when to write the torque commands, independent of ROS."""

    def __init__(
        self,
        controllers: Sequence[tuple[str, int]],
        publish: Callable[[str, list[float]], None],
        warn: Callable[[str], None] = lambda _message: None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._joints = dict(controllers)
        self._publish = publish
        self._warn = warn
        self._clock = clock
        self._lock_seen_at: float | None = None
        self._warned = False
        self._listening = {name: False for name in self._joints}
        self.enabled = False
        # Set once the lock is seen free: only a later ON is a fresh request.
        self._armed = False

    def on_active_client(self, client_id: str) -> None:
        """Follow the control lock: a non-empty client id means Control Robot ON."""
        self._lock_seen_at = self._clock()
        if not client_id:
            self._armed = True
        elif not self._armed and not self._warned:
            self._warned = True
            self._warn(
                f"control held by {client_id} when the gate started: torque stays OFF "
                "until Control Robot is turned OFF then ON"
            )
        self._set(bool(client_id) and self._armed)

    def check_lock_fresh(self) -> None:
        if self._lock_seen_at is None:
            return
        if self._clock() - self._lock_seen_at < LOCK_TIMEOUT_S:
            return
        self._lock_seen_at = None
        self._armed = False
        if self.enabled:
            self._warn(
                f"control lock not republished for {LOCK_TIMEOUT_S:g} s: torque OFF "
                "until the registry is back and Control Robot is turned OFF then ON"
            )
        self._set(False)

    def _set(self, enabled: bool) -> None:
        if enabled == self.enabled:
            return
        self.enabled = enabled
        for name in self._joints:
            self._write(name)

    def on_subscribers(self, counts: dict[str, int]) -> None:
        """Write the current state to each controller that just started listening."""
        for name in self._joints:
            listening = counts.get(name, 0) > 0
            if listening and not self._listening[name]:
                self._write(name)
            self._listening[name] = listening

    def _write(self, name: str) -> None:
        self._publish(name, torque_values(self.enabled, self._joints[name]))


def run(controllers_yaml: Path, ready_port: int) -> int:
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import DurabilityPolicy
    from rclpy.qos import QoSProfile
    from rclpy.qos import ReliabilityPolicy
    from std_msgs.msg import Float64MultiArray
    from std_msgs.msg import String

    from lucy_config_generator.controller_names import torque_enable_controllers

    controllers = torque_enable_controllers(controllers_yaml)
    if not controllers:
        print(f"no torque_enable controller in {controllers_yaml}: nothing to gate")
        return 0

    rclpy.init()
    node = Node("lucy_torque_gate")
    pubs = {
        name: node.create_publisher(Float64MultiArray, f"/{name}/commands", 10)
        for name, _count in controllers
    }

    def publish(name: str, values: list[float]) -> None:
        msg = Float64MultiArray()
        msg.data = values
        pubs[name].publish(msg)
        node.get_logger().info(f"{name}: torque {'ON' if values and values[0] else 'OFF'}")

    gate = TorqueGate(controllers, publish, node.get_logger().warning)
    latched = QoSProfile(
        depth=1,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
    )
    ready = socket.socket()
    ready.bind(("127.0.0.1", ready_port))

    def on_lock(msg: String) -> None:
        gate.on_active_client(msg.data)
        ready.listen()

    node.create_subscription(String, ACTIVE_CLIENT_TOPIC, on_lock, latched)
    node.get_logger().info(f"waiting for the control lock on {ACTIVE_CLIENT_TOPIC}")

    def poll() -> None:
        gate.check_lock_fresh()
        gate.on_subscribers({name: pub.get_subscription_count() for name, pub in pubs.items()})

    node.create_timer(POLL_PERIOD_S, poll)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        ready.close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("controllers_yaml", type=Path)
    parser.add_argument("ready_port", type=int)
    args = parser.parse_args(argv)
    return run(args.controllers_yaml, args.ready_port)


if __name__ == "__main__":
    sys.exit(main())
