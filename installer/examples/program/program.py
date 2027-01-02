"""A ghost of the robot waves in the 3D view of the Control Panel. The robot itself does not move."""

import math

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState

SWING = 0.5  # radians
SECONDS_PER_WAVE = 4


class ExampleProgram(Node):
    def __init__(self):
        super().__init__("example_program")
        self.joints = []
        self.ghost = self.create_publisher(JointState, "/lucy/target_pose", 10)
        self.create_subscription(JointState, "/joint_states", self.remember_joints, 10)
        self.create_timer(0.05, self.wave)

    def remember_joints(self, state):
        self.joints = state.name

    def wave(self):
        now = self.get_clock().now().nanoseconds / 1e9
        angle = SWING * math.sin(2 * math.pi * now / SECONDS_PER_WAVE)
        self.ghost.publish(JointState(name=self.joints, position=[angle] * len(self.joints)))


rclpy.init()
try:
    rclpy.spin(ExampleProgram())
except (KeyboardInterrupt, ExternalShutdownException):
    pass
