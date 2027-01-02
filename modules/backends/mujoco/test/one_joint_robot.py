# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from multiprocessing.shared_memory import SharedMemory
import os
from pathlib import Path
import threading
import time

from lucy_mujoco.shared_table import open_segment
from lucy_mujoco.shared_table import table_layout
from lucy_mujoco.shared_table import windows_name
import numpy as np
import yaml

MODULES = Path(__file__).resolve().parents[3]
SERVOS = MODULES / "drivers/control_chain/feetech/actuators.yaml"
GAINS = MODULES / "backends/hardware/drivers/feetech/src/feetech/gains.rs"
ACTUATOR_MODEL = "fictional/strong"
NODE = "pendulum"
OFFSET = 3.0
DIRECTION = -1
DEFAULT = 2.5
EFFORT = 10
CYCLE_S = 0.01
RESTART_TIMEOUT_S = 10.0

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


def sts3215(variant: str) -> dict:
    servos = yaml.safe_load(SERVOS.read_text(encoding="utf-8"))
    return servos["sts3215"]["variants"][variant]


class HardwareInterface:

    def __init__(self) -> None:
        self._create()

    def _create(self) -> None:
        layout = table_layout(1)
        shm_dir = os.environ["LUCY_SHM_DIR"]
        if os.name == "nt":
            name = windows_name(NODE, shm_dir)
            self._created = SharedMemory(name, create=True, size=layout.itemsize)
        else:
            self._created = None
            Path(shm_dir, f"{NODE}.shm").write_bytes(bytes(layout.itemsize))
        self._segment, self._view = open_segment(NODE)
        self.table = np.ndarray((), layout, self._view)
        self._writing = threading.Lock()
        self._stopped = threading.Event()
        self._cycles = threading.Thread(target=self._read_at_each_cycle, daemon=True)

    def restart(self) -> None:
        self.remove()
        deadline = time.monotonic() + RESTART_TIMEOUT_S
        while True:
            try:
                return self._create()
            except FileExistsError:  # Windows keeps the segment until the bridge leaves it.
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.1)

    def initialise(self) -> None:
        self.table["max_actuators"] = 1
        self.table["positions"] = np.nan

    def start_controller(self) -> None:
        self._cycles.start()

    def stop_controller(self) -> None:
        self._stopped.set()
        if self._cycles.is_alive():
            self._cycles.join()

    def _read_at_each_cycle(self) -> None:
        while not self._stopped.wait(CYCLE_S):
            with self._writing:
                self.table["command_seq"] += 2

    def command(
        self, joint_angle: float, torque_on: bool, servo_speed: float = 0.0
    ) -> None:
        with self._writing:
            self.table["command_seq"] += 1
            self.table["commands"] = joint_angle / DIRECTION + OFFSET
            self.table["velocities"] = servo_speed
            self.table["torque_enabled"] = float(torque_on)
            self.table["command_seq"] += 1

    def joint_angle(self) -> float:
        return float((self.table["positions"][0] - OFFSET) * DIRECTION)

    def remove(self) -> None:
        self.stop_controller()
        del self.table
        self._view.release()
        self._segment.close()
        if self._created is not None:
            self._created.close()
        else:
            Path(os.environ["LUCY_SHM_DIR"], f"{NODE}.shm").unlink()
