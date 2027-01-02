"""Pure decision logic for the client registry's single-writer control arbitration."""

from __future__ import annotations

ARM_NOT_ANSWERING = "the arm is not answering, check its USB cable"
SIMULATION_NOT_ANSWERING = "the simulation is not answering"
NO_SERVO_POWER = "servos are not powered, connect the power supply"


def blocked_reason(
    *, arm_answering: bool, servo_powered: bool, simulated: bool = False
) -> str:
    if not arm_answering:
        return SIMULATION_NOT_ANSWERING if simulated else ARM_NOT_ANSWERING
    if not servo_powered:
        return NO_SERVO_POWER
    return ""


def decide_control(
    *,
    client_id: str,
    acquire: bool,
    active_client: str,
    lock_owner: str,
    blocked: str,
) -> tuple[str, str, str]:
    """
    Decide the next active client for `_on_control`.

    Returns (new_active_client, refusal, locked_by).
    """
    refusal = blocked if acquire else ""
    locked_by = lock_owner if acquire else ""
    if acquire and not refusal and not locked_by:
        active_client = client_id
    elif not acquire and active_client == client_id:
        active_client = ""
    return active_client, refusal, locked_by


def decide_control_lock(
    *, owner: str, acquire: bool, lock_owner: str, active_client: str
) -> tuple[str, bool, str]:
    """
    Decide the next lock owner for `_on_control_lock`.

    Returns (new_lock_owner, success, message).
    """
    owns_or_free = lock_owner in ("", owner)
    if acquire:
        if not owns_or_free:
            return lock_owner, False, f"already locked by {lock_owner}"
        if active_client:
            return lock_owner, False, f"{active_client} has control"
        return owner, True, "locked"
    if owns_or_free:
        return "", True, "released"
    return lock_owner, False, f"locked by {lock_owner}"
