# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

import json
import os
from pathlib import Path
import time

from ament_index_python.packages import get_package_share_directory
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_store.store import ConfigStore
from lucy_teleop.follower_guard import firmware_arms
from lucy_teleop.follower_guard import SettledLeader
from lucy_teleop.leader_arm import actuator_mappings
from lucy_teleop.leader_arm import calibration_problem
from lucy_teleop.leader_arm import find_leader
from lucy_teleop.leader_arm import follower_serials
from lucy_teleop.leader_arm import follower_ticks_to_joint
from lucy_teleop.leader_arm import LeaderArm
from lucy_teleop.leader_arm import outside_problem
from lucy_teleop.leader_arm import to_follower_ticks
from lucy_teleop.soft_start import SoftStart
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import JointState
import serial
from serial.tools import list_ports
from std_msgs.msg import String
from std_srvs.srv import SetBool
from trajectory_msgs.msg import JointTrajectory
from trajectory_msgs.msg import JointTrajectoryPoint
import yaml

ENABLE_SERVICE = "/lucy/teleop_leader/enable"
FOLLOW_SERVICE = "/lucy/teleop_leader/follow"
TARGETS_TOPIC = "/lucy/teleop_leader/targets"
MEASURED_TOPIC = "/joint_states"
NOT_READING = "no leader arm is being read"
STATUS_TOPIC = "/lucy/teleop_leader/status"
JOINTS_TOPIC = "/lucy/teleop_leader/joints"
CALIBRATION_STATUS_TOPIC = "/lucy/calibration/status"
RATE_HZ = 100
MAX_MISSED_READS = RATE_HZ
OFF_MESSAGE = "off"

VOLATILE = QoSProfile(depth=1)
LATCHED = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)

GENTLE_AFTER_MISSED_READS = RATE_HZ // 5
CHECK_SERVO = (
    "no answer, or a faulty position sensor. Check its cable and power, then close and "
    "open LEADER. If it comes back, replace the servo"
)
CALIBRATE_AGAIN = (
    "Calibrate the leader arm again, in the Calibrate tab or with "
    "lerobot-calibrate --teleop.type=so101_leader"
)


class NoLeaderProfile(Exception):
    pass


class LeaderTeleop(Node):
    def __init__(self) -> None:
        super().__init__("lucy_teleop_leader")
        robot = self.declare_parameter(
            "robot_package", os.environ.get("LUCY_ROBOT_PACKAGE", "so_arm101_urdf")
        ).value
        profile_path = (
            Path(get_package_share_directory(robot))
            / "config/hardware/calibration_profile.yaml"
        )
        if not profile_path.is_file():
            raise NoLeaderProfile(
                f"{robot} has no leader arm profile, leader stays off"
            )
        profile = yaml.safe_load(profile_path.read_text(encoding="utf-8"))
        self._joints = {int(j["id"]): str(j["name"]) for j in profile["joints"]}
        self._profile = {int(j["id"]): j for j in profile["joints"]}
        self._gripper = {
            int(j["id"]) for j in profile["joints"] if j.get("motor") == "gripper"
        }
        self._store = ConfigStore(resolve_config_dir(robot))
        self._bindings = self._store.bindings_yaml
        self._ranges: dict[int, tuple[tuple[int, int], tuple[int, int]]] = {}
        self._mappings: dict[int, tuple[float, float, float]] = {}
        self._limits: dict[int, tuple[int, int]] = {}

        self._enabled = False
        self._arm: LeaderArm | None = None
        self._device = ""
        self._serial = ""
        self._calibrated: bool | None = None
        self._missed = 0
        self._message = ""
        self._problem = False
        self._available = False
        self._open_serial = ""
        self._held: set[str] = set()
        self._settle = SettledLeader()
        self._following = False
        self._soft_start = SoftStart()
        self._measured: dict[str, float] = {}

        self._status = self.create_publisher(String, STATUS_TOPIC, LATCHED)
        self._pose = self.create_publisher(JointState, JOINTS_TOPIC, VOLATILE)
        self._targets = self.create_publisher(JointTrajectory, TARGETS_TOPIC, VOLATILE)
        self.create_service(SetBool, ENABLE_SERVICE, self._on_enable)
        self.create_service(SetBool, FOLLOW_SERVICE, self._on_follow)
        self.create_subscription(
            JointState, MEASURED_TOPIC, self._on_measured, qos_profile_sensor_data
        )
        self.create_subscription(
            String, CALIBRATION_STATUS_TOPIC, self._on_calibration_status, LATCHED
        )
        self.create_timer(1.0, self._tick)
        self.create_timer(1.0 / RATE_HZ, self._step)
        self._say(OFF_MESSAGE)

    def _say(self, message: str, problem: bool = False) -> None:
        self._problem = problem
        if message != self._message:
            self._message = message
            self.get_logger().info(message)
        status = {
            "enabled": self._enabled,
            "device": self._device,
            "serial": self._serial,
            "calibrated": self._calibrated,
            "reading": self._arm is not None,
            "following": self._following,
            "available": self._available,
            "problem": problem,
            "message": message,
        }
        self._status.publish(String(data=json.dumps(status)))

    def _on_enable(self, request, response):
        if request.data and not self._enabled:
            self._enabled = True
            self._say("waiting for a SO-101 leader arm on USB")
            self._detect()
        elif not request.data:
            self._switch_off(OFF_MESSAGE)
        response.success = True
        response.message = self._message
        return response

    def _on_follow(self, request, response):
        response.success = not request.data or self._arm is not None
        response.message = "" if response.success else NOT_READING
        self._following = request.data and response.success
        if self._following:
            self._soft_start.restart(time.monotonic())
        self._say(self._message, self._problem)
        return response

    def _on_measured(self, msg: JointState) -> None:
        self._measured.update(zip(msg.name, msg.position))

    def _switch_off(self, message: str, problem: bool = False) -> None:
        self._enabled = False
        self._following = False
        self.close_arm()
        self._say(message, problem)

    def _on_calibration_status(self, msg: String) -> None:
        self._open_serial, self._held = firmware_arms(msg.data)
        if self._arm is not None and self._serial in self._held:
            self._switch_off(
                f"the firmware is using the arm on {self._device}", problem=True
            )

    def _leader(self, ports, bindings: dict) -> tuple[str | None, str]:
        device, reason = find_leader(
            ports,
            follower_serials(bindings),
            assigned=str(bindings.get("leader_adapter") or ""),
            held=self._held,
            open_serial=self._open_serial,
        )
        return self._settle.update(device, time.monotonic()), reason

    def _tick(self) -> None:
        if self._enabled and self._arm is None:
            self._detect()
        elif not self._enabled:
            self._probe()

    def _probe(self) -> None:
        """Say whether a leader arm is plugged in, without opening it, for the panel."""
        try:
            bindings = yaml.safe_load(self._bindings.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            bindings = {}
        device, _ = self._leader(list_ports.comports(), bindings)
        if (device is not None) != self._available:
            self._available = device is not None
            self._say(self._message)

    def _detect(self) -> None:
        try:
            bindings = yaml.safe_load(self._bindings.read_text(encoding="utf-8")) or {}
        except FileNotFoundError:
            bindings = {}
        except (OSError, yaml.YAMLError) as e:
            self._switch_off(f"cannot read {self._bindings}: {e}", problem=True)
            return
        ports = list_ports.comports()
        device, reason = self._leader(ports, bindings)
        if device is None:
            self._device, self._serial, self._calibrated = "", "", None
            self._say(
                reason or "checking the arm just plugged in",
                problem="plugged in:" in reason,
            )
            return
        try:
            arm = LeaderArm(device, self._joints)
            ticks = arm.read_ticks()
            stored = arm.calibration() if ticks else {}
        except serial.SerialException as e:
            self._switch_off(
                f"cannot open the leader arm on {device}: {e}", problem=True
            )
            return
        self._device = device
        self._serial = next(
            (p.serial_number or "" for p in ports if p.device == device), ""
        )
        refusal = self._check_leader(device, ticks, stored)
        if refusal:
            arm.close()
            self._switch_off(refusal, problem=True)
            return
        self._arm = arm
        self._limits = {i: (low, high) for i, (_, low, high) in stored.items()}
        self._ranges = self._both_ranges(bindings)
        try:
            self._mappings = actuator_mappings(
                yaml.safe_load(self._store.read_active_yaml()) or {}
            )
        except (OSError, yaml.YAMLError, AttributeError):
            self._mappings = {}
        mapped = (
            ""
            if self._ranges
            else " (no follower calibration found: mapped tick to tick)"
        )
        self._say(f"reading the leader arm on {device}{mapped}")

    def _unread(self, values: dict) -> str:
        return ", ".join(name for i, name in self._joints.items() if i not in values)

    def _check_leader(self, device: str, ticks: dict, stored: dict) -> str:
        """Why this leader must not be followed, or '' when it is healthy."""
        self._calibrated = None
        if not ticks:
            return f"the leader arm on {device} does not answer: check its power supply"
        if unread := self._unread(ticks):
            return f"cannot read the leader arm's {unread}: {CHECK_SERVO}"
        if unread := self._unread(stored):
            return (
                f"cannot read the calibration of the leader arm's {unread}: "
                f"{CHECK_SERVO}"
            )
        problems = [
            calibration_problem(self._profile[i], *stored[i]) for i in self._joints
        ]
        self._calibrated = not any(problems)
        return self._not_followed(problems)

    def _not_followed(self, problems: list[str]) -> str:
        found = "; ".join(p for p in problems if p)
        return (
            f"not following the leader arm: {found}. {CALIBRATE_AGAIN}" if found else ""
        )

    def _both_ranges(self, bindings: dict) -> dict:
        serial_no = bindings.get("selected_adapter")
        preset = ((bindings.get("adapters") or {}).get(serial_no) or {}).get(
            "config_name"
        )
        try:
            path = self._store.lerobot_json_path(str(preset or ""))
            follower = {
                int(m["id"]): (int(m["range_min"]), int(m["range_max"]))
                for m in json.loads(path.read_text(encoding="utf-8")).values()
            }
        except (OSError, ValueError, KeyError, TypeError):
            return {}
        if not set(self._joints) <= set(follower):
            return {}
        return {i: (self._limits[i], follower[i]) for i in self._joints}

    def _to_follower(self, servo_id: int, ticks: int) -> float:
        if servo_id not in self._ranges:
            return ticks
        leader, follower = self._ranges[servo_id]
        return to_follower_ticks(ticks, leader, follower, servo_id in self._gripper)

    def _step(self) -> None:
        if self._arm is None:
            return
        try:
            ticks = self._arm.read_ticks()
        except serial.SerialException:
            ticks = {}
        if len(ticks) < len(self._joints):
            self._on_missed_read(ticks)
            return
        refusal = self._not_followed(
            [
                outside_problem(self._profile[i], ticks[i], *self._limits[i])
                for i in self._joints
            ]
        )
        if refusal:
            self._calibrated = False
            self._switch_off(refusal, problem=True)
            return
        if self._missed >= GENTLE_AFTER_MISSED_READS:
            self._soft_start.restart(time.monotonic())
        self._missed = 0
        msg = JointState(
            name=list(self._joints.values()),
            position=[
                follower_ticks_to_joint(
                    self._to_follower(i, ticks[i]), self._mappings.get(i)
                )
                for i in self._joints
            ],
        )
        msg.header.stamp = self.get_clock().now().to_msg()
        self._pose.publish(msg)
        if self._following:
            self._send_target(msg)

    def _on_missed_read(self, ticks: dict[int, int]) -> None:
        self._missed += 1
        if self._missed < MAX_MISSED_READS:
            return
        if ticks:
            message = (
                f"cannot read the leader arm's {self._unread(ticks)}: {CHECK_SERVO}"
            )
        else:
            self._device, self._serial, self._calibrated = "", "", None
            message = "leader arm lost: plug it back in"
        self._switch_off(message, problem=True)

    def _send_target(self, pose: JointState) -> None:
        leader = dict(zip(pose.name, pose.position))
        step_ms = self._soft_start.step_ms(leader, self._measured, time.monotonic())
        if step_ms is None:
            return
        point = JointTrajectoryPoint(positions=list(pose.position))
        point.time_from_start.sec, ms = divmod(int(step_ms), 1000)
        point.time_from_start.nanosec = ms * 1_000_000
        self._targets.publish(
            JointTrajectory(joint_names=list(pose.name), points=[point])
        )

    def close_arm(self) -> None:
        self._missed = 0
        if self._arm is not None:
            self._arm.close()
            self._arm = None


def main() -> None:
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    try:
        node = LeaderTeleop()
    except NoLeaderProfile as off:
        print(off)
        rclpy.try_shutdown()
        return
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.close_arm()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
