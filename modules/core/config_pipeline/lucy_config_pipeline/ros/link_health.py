"""Pure helper for the client registry's arm-answering check."""

from __future__ import annotations

from control_msgs.msg import DynamicJointState


def lost_by_joint(msg: DynamicJointState) -> dict[str, bool]:
    lost: dict[str, bool] = {}
    for joint, interfaces in zip(msg.joint_names, msg.interface_values):
        for name, value in zip(interfaces.interface_names, interfaces.values):
            if name == "link_lost":
                lost[joint] = value >= 0.5
    return lost
