"""The calibration wizard on the emulated arm: a hand moves the joints, Playwright presses the buttons."""
from pathlib import Path

from ci_lucyd import wait_for
from ci_stack import CheckFailed, log

JOINTS = ("Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw")


def open_wizard(page):
    page.get_by_role("link", name="Configuration").click()
    wizard = page.get_by_test_id("calibration-wizard")
    wait_for_phase(wizard, "idle")
    return wizard


def wait_for_phase(wizard, phase: str) -> None:
    wait_for(f"the wizard in its phase {phase}", lambda: wizard.get_attribute("data-phase") == phase)


def press(wizard, button: str) -> None:
    wizard.get_by_role("button", name=button).click()


def take_the_middle_pose(wizard, arm) -> None:
    press(wizard, "Start calibration")
    for joint in JOINTS[1:]:
        arm.move(joint, "middle")
    press(wizard, "The arm is in this pose")
    wait_for_phase(wizard, "joints")


def sweep(arm, joint: str) -> None:
    for place in ("low", "high", "middle"):
        arm.move(joint, place)


def calibrate(page, arm) -> None:
    wizard = open_wizard(page)
    take_the_middle_pose(wizard, arm)
    for joint in JOINTS:
        wizard.get_by_role("heading", name=joint, exact=True).wait_for()
        if joint == "Pitch":
            arm.move("Elbow", "low")
        sweep(arm, joint)
        if joint == "Pitch":
            arm.move("Elbow", "middle")
        press(wizard, "Accept and continue")
    wait_for_phase(wizard, "review")
    press(wizard, "Save preset")
    press(wizard, "Activate and reload")
    wizard.wait_for(state="detached")
    log("the wizard calibrated every joint and made its preset")


def interrupt_then_restore(page, arm, memory: Path, restart) -> None:
    before = memory.read_bytes()
    wizard = open_wizard(page)
    take_the_middle_pose(wizard, arm)
    if memory.read_bytes() == before:
        raise CheckFailed("the wizard left the servos as they were at the middle pose")
    restart()
    wait_for_phase(wizard, "recovery")
    press(wizard, "Restore")
    wait_for_phase(wizard, "idle")
    if memory.read_bytes() != before:
        raise CheckFailed("the interrupted wizard did not give the servos their calibration back")
    log("the interrupted wizard gave the servos their calibration back")
