#!/usr/bin/env python3
# Copyright 2026 Lucy Robotics Team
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

from nav_msgs.msg import Odometry
import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from sensor_msgs.msg import BatteryState
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64
from vesc_msgs.msg import VescStateStamped
from wheel_kinematics import battery_fraction
from wheel_kinematics import roll_wheel
from wheel_kinematics import steering_from_servo

STEERING = ("front_left_steering", "front_right_steering")
WHEELS = (
    "front_left_wheel",
    "front_right_wheel",
    "rear_left_wheel",
    "rear_right_wheel",
)
RATE_HZ = 30.0
BATTERY_PERIOD = 1.0


class RobocarJointStates(Node):
    def __init__(self) -> None:
        super().__init__("robocar_joint_states")
        names = (
            "steering_angle_to_servo_gain",
            "steering_angle_to_servo_offset",
            "max_steering",
            "wheel_radius",
        )
        self._gain, self._offset, self._limit, self._radius = (
            self.declare_parameter(name, Parameter.Type.DOUBLE).value for name in names
        )
        self._speed = 0.0
        self._steering = 0.0
        self._wheel = 0.0
        self._cells = self.declare_parameter(
            "battery_cells", Parameter.Type.INTEGER
        ).value
        self._battery = self.create_publisher(BatteryState, "battery", 10)
        self._volts: float | None = None
        self.create_subscription(VescStateStamped, "sensors/core", self._on_vesc, 10)
        self.create_timer(BATTERY_PERIOD, self._publish_battery)
        self._publisher = self.create_publisher(JointState, "joint_states", 10)
        self.create_subscription(Odometry, "odom", self._on_odom, 10)
        self.create_subscription(
            Float64, "sensors/servo_position_command", self._on_servo, 10
        )
        self.create_timer(1.0 / RATE_HZ, self._publish)

    def _on_odom(self, odom: Odometry) -> None:
        self._speed = odom.twist.twist.linear.x

    def _on_servo(self, servo: Float64) -> None:
        self._steering = steering_from_servo(
            servo.data, self._gain, self._offset, self._limit
        )

    def _on_vesc(self, message: VescStateStamped) -> None:
        self._volts = message.state.voltage_input

    def _publish_battery(self) -> None:
        """Publish nothing once the VESC is silent, so an old charge is never shown as live."""
        if self._volts is None:
            return
        message = BatteryState()
        message.header.stamp = self.get_clock().now().to_msg()
        message.voltage = self._volts
        message.percentage = battery_fraction(self._volts, self._cells)
        message.present = True
        self._battery.publish(message)
        self._volts = None

    def _publish(self) -> None:
        self._wheel = roll_wheel(self._wheel, self._speed, 1.0 / RATE_HZ, self._radius)
        message = JointState()
        message.header.stamp = self.get_clock().now().to_msg()
        message.name = [*STEERING, *WHEELS]
        message.position = [self._steering] * len(STEERING) + [self._wheel] * len(
            WHEELS
        )
        self._publisher.publish(message)


def main() -> None:
    rclpy.init()
    rclpy.spin(RobocarJointStates())


if __name__ == "__main__":
    main()
