"""Pure helper for the client registry's arm-answering check."""

from __future__ import annotations

from control_msgs.msg import DynamicJointState


def arm_answering(msg: DynamicJointState) -> bool | None:
    flags = [
        value
        for interfaces in msg.interface_values
        for name, value in zip(interfaces.interface_names, interfaces.values)
        if name == "link_lost"
    ]
    if not flags:
        return None
    return not any(flag >= 0.5 for flag in flags)
