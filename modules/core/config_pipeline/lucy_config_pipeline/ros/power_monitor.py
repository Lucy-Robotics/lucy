"""Pure helpers for the client registry's servo-power check."""

from __future__ import annotations

from collections.abc import Callable
import math

from control_msgs.msg import DynamicJointState
from lucy_config_generator.actuators import actuator_values_by_joint
import yaml


def extract_voltages(msg: DynamicJointState) -> dict[str, float]:
    return {
        joint: value
        for joint, interfaces in zip(msg.joint_names, msg.interface_values)
        for name, value in zip(interfaces.interface_names, interfaces.values)
        if name == "voltage" and not math.isnan(value)
    }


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
