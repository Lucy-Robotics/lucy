"""Shared helper: torque commands for the forward controllers."""

from __future__ import annotations


def torque_command_values(enabled: bool, joint_count: int) -> list[float]:
    """One ``torque_enable`` command per joint: 1.0 when Control Robot is ON."""
    value = 1.0 if enabled else 0.0
    return [value] * joint_count


def torque_publishers_matched(pubs: dict[str, tuple]) -> bool:
    """Return whether every commands publisher has at least one subscription."""
    if not pubs:
        return True
    return all(pub.get_subscription_count() > 0 for pub, _count in pubs.values())


def wait_for_torque_match(pubs: dict[str, tuple], wait_for, timeout_s: float) -> bool:
    """
    Poll until torque command publishers are matched, or ``timeout_s`` elapses.

    ``wait_for`` is the supervisor's bounded poll helper. Returns whether every
    publisher reported a subscription before the deadline.
    """
    if not pubs:
        return True
    return bool(wait_for(lambda: torque_publishers_matched(pubs), timeout_s))
