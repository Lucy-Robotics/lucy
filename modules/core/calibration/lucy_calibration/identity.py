"""Decide what a connected arm is, and whether it is safe to drive."""

from __future__ import annotations

from dataclasses import dataclass

from lucy_calibration.store import ConfigStore
from lucy_config_generator.safe_strings import SAFE_STRING
import yaml

from .firmware_client import FirmwareUnreachable
from .rules.ticks import TICKS_PER_TURN

# A servo that has not answered for this long is not on the bus any more.
FRESH_READ_MS = 500


@dataclass(frozen=True)
class Identity:
    """What boot routing and the control gate act on."""

    state: str
    adapter_serial: str = ""
    matched_config: str = ""
    config_active: bool = False
    control_allowed: bool = False
    message: str = ""


def valid_serial(serial: object) -> bool:
    """Whether a USB iSerial can identify an arm and be stored in a preset."""
    return (
        isinstance(serial, str)
        and bool(serial.strip())
        and bool(SAFE_STRING.fullmatch(serial))
    )


def servos_fresh(status: dict) -> bool:
    """Whether every servo answered recently. The bus link alone doesn't show this."""
    servos = status.get("servos") or []
    return bool(servos) and all(
        s.get("age_ms") is not None and s["age_ms"] < FRESH_READ_MS for s in servos
    )


def stored_calibration_problem(joint: dict, record: dict) -> str:
    """Why the calibration a servo stores can't be trusted, or '' when it can."""
    if record["homing_offset"] == 0:
        return f"{joint['name']} has its factory settings, it was replaced or reset"
    low, high = record["min_limit"], record["max_limit"]
    span = high - low
    if joint.get("full_turn"):
        return ""
    if span >= TICKS_PER_TURN - 1:
        return f"{joint['name']} stores limits {low}-{high}: the factory limits, no calibration"
    if span < joint["min_span"]:
        return (
            f"{joint['name']} stores limits {low}-{high}: a range of {span} ticks,"
            f" short of a full sweep ({joint['min_span']})"
        )
    return ""


_LINK_STATES = {
    "no_adapter": "No USB adapter is connected.",
    "ambiguous": "Several USB adapters are connected: choose which arm to use.",
    "selected_missing": "The chosen USB adapter is not connected.",
    "open_failed": "The USB adapter could not be opened.",
}


def decide(
    *,
    status: dict | None,
    store: ConfigStore,
    homing: list[dict] | None,
    joint_ids_by_actuator: dict[str, int],
    joints: list[dict] | None = None,
) -> Identity:
    """Apply the boot routing table to what the firmware reports."""
    if store.read_journal():
        return Identity(
            "recovery", message="A calibration was interrupted: resume or restore it."
        )
    if status is None:
        return Identity("unreachable", message="The host firmware is not answering.")

    link = status.get("link")
    if link in _LINK_STATES:
        return Identity(link, message=_LINK_STATES[link])
    if link != "open":
        return Identity("unreachable", message="The bus is not open.")
    serial = status.get("open_serial")
    if not valid_serial(serial):
        return Identity(
            "no_serial",
            message="This USB adapter has no usable serial number to identify it by.",
        )
    if not servos_fresh(status):
        return Identity(
            "bus_dead",
            adapter_serial=serial,
            message="Some servos are not answering: check power and wiring.",
        )

    if serial == store.leader_adapter():
        return Identity(
            "leader",
            adapter_serial=serial,
            message="This is the leader arm: plug in the follower, or choose it in Calibrate.",
        )
    config = store.bound_config(serial)
    if not config and homing is not None and joints:
        stored = {r["id"]: r for r in homing}
        if all(
            j["id"] in stored and not stored_calibration_problem(j, stored[j["id"]])
            for j in joints
        ):
            return Identity(
                "offsets_differ",
                adapter_serial=serial,
                message="A calibration is stored on the arm: apply it, or calibrate here.",
            )
    if not config:
        return Identity(
            "no_binding",
            adapter_serial=serial,
            message="This arm has not been calibrated here.",
        )

    active = store.get_active_name() == config
    expected = store.read_calibration_block(config).get("homing_offsets") or {}
    if homing is not None and expected:
        found = {r["id"]: r["homing_offset"] for r in homing}
        if any(
            found.get(joint_ids_by_actuator.get(actuator)) != offset
            for actuator, offset in expected.items()
        ):
            # Limits alone prove nothing: presets before #46 left 0-4095 in the servos.
            stored = {r["id"]: r for r in homing}
            if any(
                stored_calibration_problem(j, stored[j["id"]])
                for j in joints or []
                if j["id"] in stored
            ):  # e.g. a replaced servo: the whole arm needs calibrating
                return Identity(
                    "no_binding",
                    adapter_serial=serial,
                    message="No calibration found on the arm: calibrate it.",
                )
            return Identity(
                "offsets_differ",
                adapter_serial=serial,
                matched_config=config,
                config_active=active,
                message="This arm was recalibrated elsewhere: its preset no longer applies.",
            )
    return Identity(
        "match",
        adapter_serial=serial,
        matched_config=config,
        config_active=active,
        control_allowed=active,
        message="Calibrated arm recognised.",
    )


def arm_role(store: ConfigStore, serial: str) -> str:
    if serial == store.leader_adapter():
        return "leader"
    return "follower" if serial == store.selected_adapter() else ""


def plugged_arms(status: dict, store: ConfigStore, identity: Identity) -> list[dict]:
    arms: dict[str, dict] = {}
    for adapter in status.get("adapters") or []:
        serial = adapter.get("serial")
        if not serial or serial in arms:
            continue
        is_open = serial == status.get("open_serial")
        preset = store.bound_config(serial)
        arms[serial] = {
            "serial": serial,
            "port": adapter.get("port"),
            "open": is_open,
            "role": arm_role(store, serial),
            "preset": preset,
            "state": identity.state if is_open else ("known" if preset else "unknown"),
        }
    return list(arms.values())


def resolve_identity(
    *, profile: dict | None, real: bool, backend, store: ConfigStore
) -> Identity:
    """Resolve what the calibration node's identity service and control gate both need."""
    if profile is None:
        return Identity("unsupported", control_allowed=True)
    if not real:
        return Identity("simulated", control_allowed=True, config_active=True)
    try:
        status = backend.status()
    except FirmwareUnreachable:
        status = None
    homing = None
    if status is not None and status.get("link") == "open":
        try:
            reply = backend.read_homing()
            homing = reply.get("homing") if reply.get("ok") else None
        except FirmwareUnreachable:
            pass
    return decide(
        status=status,
        store=store,
        homing=homing,
        joint_ids_by_actuator=_actuator_ids(store),
        joints=profile["joints"],
    )


def _actuator_ids(store: ConfigStore) -> dict[str, int]:
    try:
        config = yaml.safe_load(store.read_active_yaml())
    except (OSError, yaml.YAMLError):
        return {}
    return {
        str(a["id"]): int(a["physical_pin"])
        for a in (config or {}).get("actuators") or []
        if a.get("physical_pin") is not None
    }
