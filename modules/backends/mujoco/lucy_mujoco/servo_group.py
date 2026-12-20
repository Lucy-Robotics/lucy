# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""The servos of one ros2_control node, read from the robot description."""

from __future__ import annotations

from dataclasses import dataclass
import xml.etree.ElementTree as ET

import numpy as np


@dataclass(frozen=True)
class ServoGroup:
    """
    Servos in the order of their shared memory slots.

    Shared memory holds servo angles and the robot model joint angles; the conversions are
    those of ``joint_config.cpp`` in lucy_ros2_control.
    """

    node: str
    joints: tuple[str, ...]
    motors: tuple[str | None, ...]
    offset: np.ndarray
    gain: np.ndarray
    default: np.ndarray

    def joint_angles(self, servo_angles: np.ndarray) -> np.ndarray:
        return (servo_angles - self.offset) * self.gain

    def servo_angles(self, joint_angles: np.ndarray) -> np.ndarray:
        return joint_angles / self.gain + self.offset

    def servo_torques(self, joint_torques: np.ndarray) -> np.ndarray:
        return joint_torques * self.gain


def _values(block: ET.Element, param: str) -> np.ndarray:
    return np.array(
        [float(j.findtext(f"param[@name='{param}']")) for j in block.iterfind("joint")]
    )


def servo_groups(urdf_xml: str) -> list[ServoGroup]:
    return [
        ServoGroup(
            node=block.findtext("hardware/param[@name='node_name']").strip(),
            joints=tuple(joint.get("name") for joint in block.iterfind("joint")),
            motors=tuple(
                joint.findtext("param[@name='motor']")
                for joint in block.iterfind("joint")
            ),
            offset=_values(block, "offset"),
            gain=_values(block, "direction") * _values(block, "scale"),
            default=_values(block, "default"),
        )
        for block in ET.fromstring(urdf_xml).iterfind("ros2_control")
    ]
