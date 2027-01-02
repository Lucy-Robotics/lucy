#!/usr/bin/env python3
# Copyright 2026-2027 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import math
import time

from ackermann_msgs.msg import AckermannDriveStamped
from drive_lock import drive_live
from nav_msgs.msg import Odometry
import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool
from wheel_kinematics import advance
from wheel_kinematics import Pose
from wheel_kinematics import roll_wheel

STEERING = ("front_left_steering", "front_right_steering")
WHEELS = (
    "front_left_wheel",
    "front_right_wheel",
    "rear_left_wheel",
    "rear_right_wheel",
)
RATE_HZ = 30.0


class RobocarEmulator(Node):
    def __init__(self) -> None:
        super().__init__("robocar_emulator")
        self._wheelbase, self._radius, self._limit = (
            self.declare_parameter(name, Parameter.Type.DOUBLE).value
            for name in ("wheelbase", "wheel_radius", "max_steering")
        )
        self._pose = Pose(0.0, 0.0, 0.0)
        self._wheel = 0.0
        self._speed = 0.0
        self._steering = 0.0
        self._command = (0.0, 0.0)
        self._drive_at: float | None = None
        self._unlocked_at: float | None = None
        self._odom = self.create_publisher(Odometry, "odom", 10)
        self._joints = self.create_publisher(JointState, "joint_states", 10)
        self.create_subscription(AckermannDriveStamped, "drive", self._on_drive, 1)
        self.create_subscription(Bool, "drive_enable", self._on_lock, 1)
        self.create_timer(1.0 / RATE_HZ, self._step)

    def _on_drive(self, message: AckermannDriveStamped) -> None:
        self._command = (message.drive.speed, message.drive.steering_angle)
        self._drive_at = time.monotonic()

    def _on_lock(self, message: Bool) -> None:
        self._unlocked_at = None if message.data else time.monotonic()

    def _step(self) -> None:
        dt = 1.0 / RATE_HZ
        if drive_live(time.monotonic(), self._drive_at, self._unlocked_at):
            speed, steering = self._command
            self._speed = speed
            self._steering = max(-self._limit, min(self._limit, steering))
        else:
            self._speed = 0.0
        self._pose = advance(
            self._pose, self._speed, self._steering, dt, self._wheelbase
        )
        self._wheel = roll_wheel(self._wheel, self._speed, dt, self._radius)
        stamp = self.get_clock().now().to_msg()
        self._publish_odom(stamp)
        joints = JointState()
        joints.header.stamp = stamp
        joints.name = [*STEERING, *WHEELS]
        joints.position = [self._steering] * len(STEERING) + [self._wheel] * len(WHEELS)
        self._joints.publish(joints)

    def _publish_odom(self, stamp) -> None:
        odom = Odometry()
        odom.header.stamp = stamp
        odom.header.frame_id = "odom"
        odom.child_frame_id = "base_link"
        odom.pose.pose.position.x = self._pose.x
        odom.pose.pose.position.y = self._pose.y
        odom.pose.pose.orientation.z = math.sin(self._pose.yaw / 2)
        odom.pose.pose.orientation.w = math.cos(self._pose.yaw / 2)
        odom.twist.twist.linear.x = self._speed
        odom.twist.twist.angular.z = (
            self._speed * math.tan(self._steering) / self._wheelbase
        )
        self._odom.publish(odom)


def main() -> None:
    rclpy.init()
    rclpy.spin(RobocarEmulator())


if __name__ == "__main__":
    main()
