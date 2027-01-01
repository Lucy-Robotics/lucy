#!/usr/bin/env python3
from __future__ import annotations

import faulthandler
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager

from ci_calibration_wizard import calibrate, interrupt_then_restore
from ci_lucyd import RUN, join_robot_graph, lucyctl, lucyd_running, print_unit_logs, stop_lucy, wait_for
from ci_lucyd_smoke import check_nothing_left, connect, kill, processes, start_lucyd
from ci_panel_checks import drag_slider
from ci_stack import (
    CLEANUP_TIMEOUT_S,
    MOVE_TIMEOUT_S,
    PANEL_PORT,
    ROOT,
    CheckFailed,
    Ros,
    diff,
    exit_skipping_ros_teardown,
    log,
    port_open,
)
from lucyd_client import LucydError

ROBOT = "so_arm101_urdf"
HARDWARE = f"lucy.hardware@{ROBOT}"
EMULATOR = f"lucy.emulator@{ROBOT}"
EMULATED_HARDWARE = f"lucy.emulated_hardware@{ROBOT}"
SERVOS_LOG = RUN / "logs" / f"emulated_hardware.servos@{ROBOT}.log"
EMULATED_USB = ROOT / ".lucy" / "emulated_usb"
USB_OF_THE_BACKEND = RUN / ROBOT / "emulated_usb"
HOLD = "servos that hold"
STILL_RAD = 0.03
DRIVEN_RAD = 0.3
START_TIMEOUT_S = 180.0
PAGE_TIMEOUT_S = 60.0
CLICK_TIMEOUT_MS = 5000


class PluggedArm:
    command = f"ros2 run lucy_emulated_hardware simulated-arm modules/robots/{ROBOT} .lucy/headless"

    def __init__(self) -> None:
        self.process = subprocess.Popen(
            self.command.split(), cwd=ROOT, start_new_session=True, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        self.is_holding = False
        self.is_plugged_in = threading.Event()
        self.is_hand_there = threading.Event()
        threading.Thread(target=self._listen, daemon=True).start()
        if not self.is_plugged_in.wait(START_TIMEOUT_S):
            raise CheckFailed("the simulated arm never plugged in")

    def _listen(self) -> None:
        for line in self.process.stdout:
            log(f"arm: {line.strip()}")
            if "plugged in" in line:
                self.is_plugged_in.set()
            if "hand is there" in line:
                self.is_hand_there.set()
            if HOLD in line:
                self.is_holding = "limp" not in line

    def unplug(self) -> None:
        if self.process.poll() is not None:
            return
        os.killpg(self.process.pid, signal.SIGHUP)
        self.process.wait(CLEANUP_TIMEOUT_S)


class NewArmInHand(PluggedArm):
    command = f"python .github/scripts/ci_arm_in_hand.py modules/robots/{ROBOT}"

    def _ask(self, line: str) -> None:
        self.process.stdin.write(f"{line}\n")
        self.process.stdin.flush()

    def move(self, joint: str, place: str) -> None:
        self.is_hand_there.clear()
        self._ask(f"{joint} {place}")
        if not self.is_hand_there.wait(MOVE_TIMEOUT_S):
            raise CheckFailed(f"the hand never brought {joint} to {place}")

    def let_go(self) -> None:
        self._ask("release")


class ArmOfTheBackend:

    @property
    def is_holding(self) -> bool:
        holds = [line for line in SERVOS_LOG.read_text(errors="replace").splitlines() if HOLD in line]
        return bool(holds) and "limp" not in holds[-1]


def open_panel(browser):
    page = browser.new_context(viewport={"width": 1600, "height": 1000}).new_page()
    page.set_default_timeout(PAGE_TIMEOUT_S * 1000)
    page.add_init_script("localStorage.setItem('gettingStartedCompleted', 'true')")
    page.goto(f"http://127.0.0.1:{PANEL_PORT}/")
    return page


def apply_calibration_of_the_arm(page) -> None:
    from playwright.sync_api import TimeoutError as PopupClosed

    page.get_by_text(re.compile("^configuration$", re.I)).first.wait_for()
    badge = page.get_by_test_id("follower-calibration-badge")
    presses = 0

    def is_confirmed() -> bool:
        nonlocal presses
        presses += 1
        try:
            badge.get_by_role("button", name="Apply").click(timeout=CLICK_TIMEOUT_MS)
            page.locator(".ant-popconfirm").get_by_role("button", name="Apply").click(timeout=CLICK_TIMEOUT_MS)
        except PopupClosed:
            return False
        return True

    wait_for("the calibration of the arm confirmed", is_confirmed, START_TIMEOUT_S)
    log(f"calibration confirmed, presses of Apply: {presses}")
    badge.wait_for(state="detached")


@contextmanager
def robot_graph():
    ros = join_robot_graph(ROBOT)
    import rclpy

    ros.backup_heartbeat = sys.platform != "linux"
    try:
        yield ros
    finally:
        ros.close()
        rclpy.shutdown()


def take_control(page, arm: PluggedArm | ArmOfTheBackend, ros: Ros) -> None:
    ros.wait_for("the arm", bool, START_TIMEOUT_S)
    before = ros.wait_settled()
    page.locator("button[aria-label='Control Robot']:enabled").click()
    in_control = page.locator("button[aria-label='Control Robot'][aria-pressed='true']")
    confirm = page.get_by_role("button", name="Take Control Anyway")
    in_control.or_(confirm).first.wait_for()
    if confirm.is_visible():
        confirm.click()
    in_control.wait_for()
    wait_for("the arm holding", lambda: arm.is_holding)
    moved = diff(before, ros.wait_settled())
    if moved > STILL_RAD:
        raise CheckFailed(f"taking control moved the arm by {moved:.3f} rad")
    log(f"control taken, the arm moved by {moved:.4f} rad")


def switch_to_the_emulator(client, arm: PluggedArm) -> None:
    client.stop(HARDWARE)

    def emulator_is_accepted() -> bool:
        try:
            client.start(EMULATOR, [ROBOT])
        except LucydError:
            return False
        return True

    wait_for("lucyd accepting the emulator", emulator_is_accepted, START_TIMEOUT_S)
    if arm.is_holding:
        raise CheckFailed("the emulator started while the arm was holding")
    log("the arm was limp when the emulator started")


def run_from_the_menu(page, plugged: PluggedArm) -> None:
    lucyctl("start", EMULATED_HARDWARE, "--wait")
    apply_calibration_of_the_arm(page)
    arm = ArmOfTheBackend()
    with robot_graph() as ros:
        take_control(page, arm, ros)
    if plugged.is_holding:
        raise CheckFailed("the backend reached an arm plugged in elsewhere")
    lucyctl("stop", EMULATED_HARDWARE, "--wait")
    if arm.is_holding:
        raise CheckFailed("the emulated arm still holds once its backend stopped")
    log("the backend of the menu drove its own arm only")


def drive_then_release(page, arm: PluggedArm) -> None:
    with robot_graph() as ros:
        take_control(page, arm, ros)
        start = ros.snapshot()
        drag_slider(page, 0, 0.7)
        ros.wait_for("the arm following its slider", lambda now: diff(start, now) > DRIVEN_RAD)
    page.locator("button[aria-label='Control Robot']").click()
    wait_for("the arm limp once released", lambda: not arm.is_holding)
    log("the calibrated arm followed a slider")


def restart_hardware() -> None:
    lucyctl("stop", HARDWARE, "--wait")
    lucyctl("start", HARDWARE, "--wait")


def calibrate_a_new_arm(page, arm: NewArmInHand) -> None:
    lucyctl("start", HARDWARE, "--wait")
    calibrate(page, arm)
    arm.let_go()
    drive_then_release(page, arm)
    interrupt_then_restore(page, arm, EMULATED_USB / "servo_memory", restart_hardware)
    arm.let_go()
    page.get_by_role("link", name="CONTROL", exact=True).click()


def stop_lucyd(lucyd: subprocess.Popen, arm: PluggedArm) -> None:
    os.killpg(lucyd.pid, signal.SIGTERM)
    wait_for("the arm limp once lucyd is told to stop", lambda: not arm.is_holding)
    log("the arm went limp with lucyd")


def exercise(lucyd: subprocess.Popen, arm: PluggedArm) -> None:
    from playwright.sync_api import sync_playwright

    client = connect(lucyd)
    lucyctl("start", "control_panel.session", "--wait")
    lucyctl("start", HARDWARE, "--wait")
    wait_for("the control panel", lambda: port_open(PANEL_PORT), START_TIMEOUT_S)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        first = open_panel(browser)
        apply_calibration_of_the_arm(first)
        with robot_graph() as ros:
            take_control(first, arm, ros)
            second = open_panel(browser)
            take_control(second, arm, ros)
            switch_to_the_emulator(client, arm)
        lucyctl("stop", EMULATOR, "--wait")
        run_from_the_menu(second, arm)
        lucyctl("start", HARDWARE, "--wait")
        with robot_graph() as ros:
            take_control(second, arm, ros)
        lucyctl("stop", HARDWARE, "--wait")
        arm.unplug()
        new_arm = NewArmInHand()
        try:
            calibrate_a_new_arm(second, new_arm)
            with robot_graph() as ros:
                take_control(second, new_arm, ros)
            stop_lucyd(lucyd, new_arm)
        finally:
            new_arm.unplug()


def main() -> int:
    if lucyd_running():
        log("FAIL: Lucy already runs in this clone, stop it first")
        return 1
    os.environ["LUCY_EMULATED_USB"] = str(EMULATED_USB)
    shutil.rmtree(USB_OF_THE_BACKEND, ignore_errors=True)
    shutil.rmtree(EMULATED_USB, ignore_errors=True)
    calibrations = tempfile.TemporaryDirectory()
    os.environ["LUCY_DATA_DIR"] = calibrations.name
    arm = lucyd = None
    try:
        arm = PluggedArm()
        before = processes()
        lucyd = start_lucyd()
        exercise(lucyd, arm)
        check_nothing_left(before)
    except Exception as exc:
        log(f"FAIL: {exc}")
        print_unit_logs()
        return 1
    finally:
        faulthandler.dump_traceback_later(CLEANUP_TIMEOUT_S, exit=True)
        stop_lucy()
        if lucyd:
            kill(lucyd)
        if arm:
            arm.unplug()
        calibrations.cleanup()
    log("PASS")
    return 0


if __name__ == "__main__":
    exit_skipping_ros_teardown(main())
