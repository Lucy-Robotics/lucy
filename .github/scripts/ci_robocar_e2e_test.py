#!/usr/bin/env python3

from __future__ import annotations

import faulthandler
import math
import os
import re
import time

from ci_lucyd import (
    START_TIMEOUT_S,
    join_robot_graph,
    lucyd_running,
    print_unit_logs,
    start_lucy,
    stop_lucy,
    wait_for,
    zenoh_client,
)
from ci_stack import (
    CLEANUP_TIMEOUT_S,
    PANEL_PORT,
    ROOT,
    CheckFailed,
    Ros,
    check_robot_identity,
    exit_skipping_ros_teardown,
    log,
)

ROBOT = "robocar_urdf"
ZENOH_CLIENT = zenoh_client(ROBOT)
SCREENSHOT = ROOT / "log" / f"panel_e2e_{ROBOT}.png"
PAGE_TIMEOUT_S = 120.0
STILL_S = 2.0
STOP_LIMIT_S = 1.0
DEADMAN, THROTTLE = "4", "7"
FAKE_GAMEPAD = """
localStorage.setItem('gettingStartedCompleted', 'true');
window.ciPad = {
    id: 'CI gamepad', index: 0, connected: true, mapping: 'standard', axes: [0, 0, 0, 0],
    buttons: Array.from({ length: 17 }, () => ({ pressed: false, value: 0 })),
};
navigator.getGamepads = () => [window.ciPad];
"""
SET_GAMEPAD = """({ buttons, steering }) => {
    window.ciPad.axes[0] = steering;
    window.ciPad.buttons = window.ciPad.buttons.map((_, i) => ({ pressed: i in buttons, value: buttons[i] ?? 0 }));
}"""


class Car:
    def __init__(self, ros: Ros) -> None:
        from nav_msgs.msg import Odometry

        self.odom = None
        self.moved_at = 0.0
        ros.node.create_subscription(Odometry, "/odom", self._on_odom, 10)

    def _on_odom(self, msg) -> None:
        self.odom = msg
        if self.speed() != 0:
            self.moved_at = time.time()

    def travelled(self) -> float:
        position = self.odom.pose.pose.position
        return math.hypot(position.x, position.y)

    def yaw(self) -> float:
        rotation = self.odom.pose.pose.orientation
        return 2 * math.atan2(rotation.z, rotation.w)

    def speed(self) -> float:
        return self.odom.twist.twist.linear.x


def press(page, buttons: dict[str, float], steering: float = 0.0) -> None:
    page.evaluate(SET_GAMEPAD, {"buttons": buttons, "steering": steering})


def start_robocar(page) -> None:
    page.goto(f"http://127.0.0.1:{PANEL_PORT}/")
    page.get_by_role("button", name=re.compile(r"^Robot: ")).click()
    page.get_by_role("menuitem", name="Robocar").click()
    wait_for("the robocar's ROS graph", ZENOH_CLIENT.is_file, START_TIMEOUT_S)
    log("picked Robocar in the panel's robot menu")


def drive(page, car: Car) -> None:
    wait_for("/odom", lambda: car.odom is not None, START_TIMEOUT_S)
    page.get_by_text("Take control to drive.").wait_for()
    press(page, {DEADMAN: 1, THROTTLE: 1})
    time.sleep(STILL_S)
    if car.travelled() > 0:
        raise CheckFailed("the gamepad moved the car without Control Robot")
    press(page, {})
    log("without Control Robot the gamepad leaves the car still")

    page.get_by_role("button", name=re.compile(r"^Control Robot(: ON)?$")).first.click()
    page.get_by_label("Command", exact=True).wait_for()
    log("Control Robot is ON and the drive is armed")
    time.sleep(1.0)

    press(page, {DEADMAN: 1, THROTTLE: 1})
    wait_for("the car moving forward", lambda: car.travelled() > 0.5 and car.speed() > 0)
    log(f"the throttle drove the car {car.travelled():.2f} m")

    yaw = car.yaw()
    press(page, {DEADMAN: 1, THROTTLE: 0.5}, steering=-1.0)
    wait_for("the car turning left", lambda: car.yaw() > yaw + 0.2)
    log("the left stick turned the car left")

    press(page, {THROTTLE: 1})
    released_at = time.time()
    time.sleep(STILL_S)
    stop_delay = car.moved_at - released_at
    if car.speed() != 0 or stop_delay > STOP_LIMIT_S:
        raise CheckFailed(f"the car still moved {stop_delay:.2f} s after the deadman was released")
    log(f"releasing the deadman stopped the car in {max(stop_delay, 0):.2f} s")


def run() -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("LUCY_E2E_BROWSER") or None)
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        page.set_default_timeout(PAGE_TIMEOUT_S * 1000)
        page.on("console", lambda m: m.type == "error" and log(f"browser: {m.text}"))
        page.add_init_script(FAKE_GAMEPAD)
        try:
            start_robocar(page)
            ros = join_robot_graph(ROBOT)
            car = Car(ros)
            check_robot_identity(ros, ROBOT)
            drive(page, car)
        finally:
            SCREENSHOT.parent.mkdir(exist_ok=True)
            page.screenshot(path=str(SCREENSHOT), full_page=True)
            log(f"screenshot: {SCREENSHOT}")
            browser.close()


def main() -> int:
    if lucyd_running():
        log("FAIL: Lucy already runs in this clone, stop it first")
        return 1
    ZENOH_CLIENT.unlink(missing_ok=True)
    try:
        start_lucy()
        run()
    except Exception as exc:
        log(f"FAIL: {exc}")
        print_unit_logs()
        return 1
    finally:
        faulthandler.dump_traceback_later(CLEANUP_TIMEOUT_S, exit=True)
        stop_lucy()
    log("PASS: the gamepad drives the emulated robocar")
    return 0


if __name__ == "__main__":
    exit_skipping_ros_teardown(main())
