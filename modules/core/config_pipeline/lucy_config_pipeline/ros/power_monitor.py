"""Pure helpers for the client registry's servo-power check."""

from __future__ import annotations

from collections.abc import Callable
import math

from control_msgs.msg import DynamicJointState
from lucy_config_generator.actuators import actuator_values_by_joint
import yaml

VOLTAGE_HOLD_S = 0.5  # 2 missed reads in a row at 60 Hz, one read every 10 ticks


def extract_voltages(msg: DynamicJointState) -> dict[str, float]:
    return {
        joint: value
        for joint, interfaces in zip(msg.joint_names, msg.interface_values)
        for name, value in zip(interfaces.interface_names, interfaces.values)
        if name == "voltage" and not math.isnan(value)
    }


def hold_missed_reads(
    volts: dict[str, float], last_reads: dict[str, tuple[float, float]], now: float
) -> dict[str, float]:
    held = {}
    for joint, value in volts.items():
        if value > 0.0:
            last_reads[joint] = (value, now)
        last, read_at = last_reads.get(joint, (value, now))
        held[joint] = last if now - read_at < VOLTAGE_HOLD_S else value
    return held


def load_min_volts(
    read_active_config: Callable[[], str],
) -> tuple[dict[str, float], str]:
    try:
        config = yaml.safe_load(read_active_config()) or {}
        return actuator_values_by_joint(config, "min_volts"), ""
    except (OSError, KeyError, yaml.YAMLError) as e:
        return {}, str(e)


def supply_present(volts: dict[str, float], min_volts: dict[str, float]) -> bool:
    if volts and all(value <= 0.0 for value in volts.values()):
        return False
    return all(
        volts[joint] >= min_volts[joint] for joint in volts if joint in min_volts
    )
