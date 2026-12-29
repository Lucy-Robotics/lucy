"""Pure helper for the client registry's arm-answering check."""

from __future__ import annotations

from control_msgs.msg import DynamicJointState


def arm_answering(msg: DynamicJointState) -> bool:
    return not any(
        name == "link_lost" and value >= 0.5
        for interfaces in msg.interface_values
        for name, value in zip(interfaces.interface_names, interfaces.values)
    )
