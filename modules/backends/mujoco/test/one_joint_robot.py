# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""A pendulum on a fixed base, and the ros2_control side of its shared memory."""

from multiprocessing.shared_memory import SharedMemory

from lucy_mujoco.shared_table import segment_name
from lucy_mujoco.shared_table import table_layout
import numpy as np

NODE = "pendulum"
OFFSET = 3.0
DIRECTION = -1
DEFAULT = 2.5
EFFORT = 10

URDF = f"""
<robot name="pendulum">
  <link name="base">
    <inertial>
      <mass value="1"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/>
    </inertial>
    <collision><origin xyz="0 0 1"/><geometry><box size="0.1 0.1 0.1"/></geometry></collision>
  </link>
  <link name="arm">
    <inertial>
      <origin xyz="0.2 0 0"/><mass value="0.6"/>
      <inertia ixx="0.001" iyy="0.001" izz="0.001" ixy="0" ixz="0" iyz="0"/>
    </inertial>
    <collision><origin xyz="0.1 0 0"/><geometry><box size="0.2 0.04 0.04"/></geometry></collision>
  </link>
  <link name="root"/>
  <joint name="root_to_base" type="fixed"><parent link="root"/><child link="base"/></joint>
  <joint name="Shoulder" type="revolute">
    <origin xyz="0 0 1"/><parent link="base"/><child link="arm"/><axis xyz="0 1 0"/>
    <limit effort="{EFFORT}" velocity="10" lower="-1.5" upper="1.5"/>
  </joint>
  <ros2_control name="Pendulum" type="system">
    <hardware><param name="node_name">{NODE}</param></hardware>
    <joint name="Shoulder">
      <param name="offset">{OFFSET}</param>
      <param name="direction">{DIRECTION}</param>
      <param name="scale">1</param>
      <param name="default">{DEFAULT}</param>
    </joint>
  </ros2_control>
</robot>
"""


class HardwareInterface:
    """Creates and writes the segment as ``LucySystemHardware`` does."""

    def __init__(self) -> None:
        layout = table_layout(1)
        self._memory = SharedMemory(
            segment_name(NODE), create=True, size=layout.itemsize
        )
        self.table = np.ndarray((), layout, self._memory.buf)

    def initialise(self) -> None:
        self.table["max_actuators"] = 1
        self.table["positions"] = np.nan

    def command(self, joint_angle: float, torque_on: bool) -> None:
        self.table["command_seq"] += 1
        self.table["commands"] = joint_angle / DIRECTION + OFFSET
        self.table["torque_enabled"] = float(torque_on)
        self.table["command_seq"] += 1

    def joint_angle(self) -> float:
        return float((self.table["positions"][0] - OFFSET) * DIRECTION)

    def remove(self) -> None:
        del self.table
        self._memory.close()
        self._memory.unlink()
