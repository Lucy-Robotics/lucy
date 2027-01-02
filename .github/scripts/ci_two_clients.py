#!/usr/bin/env python3

from __future__ import annotations

import json
import math
import struct
import time

from ci_stack import API_PORT, PANEL_PORT, CheckFailed, Ros, diff, log
from ci_websocket import WebSocket

ROBOT = "so_arm101_urdf"
MOVED_RAD = 0.05
SAME_RAD = 0.02
LONG_MOVE_MS = 30_000
ENABLED_SLIDER = ".joint-control-card .ant-slider:not(.ant-slider-disabled)"
JOINT_HANDLE = ".joint-control-card .ant-slider-handle"
MEASURED_POSITION = ".joint-control-card [aria-label^='Actual: ']"
WITHOUT_MESHES = """
localStorage.setItem('gettingStartedCompleted', 'true');
const fetchAll = window.fetch;
window.fetch = (url, ...rest) => String(url).includes('/robot/mesh') ? new Promise(() => {}) : fetchAll(url, ...rest);
"""


def open_second_page(browser, timeout_s: float):
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    page.set_default_timeout(timeout_s * 1000)
    page.add_init_script(WITHOUT_MESHES)
    page.goto(f"http://127.0.0.1:{PANEL_PORT}/")
    page.locator(MEASURED_POSITION).first.wait_for()
    return page


def check_shows(page, ros: Ros, joint: str) -> None:
    def shown() -> float:
        return math.radians(float(page.locator(JOINT_HANDLE).first.get_attribute("aria-valuenow")))

    ros.wait_for(f"{joint} where the second page shows it", lambda s: abs(shown() - s[joint]) < SAME_RAD)


def check_stays(ros: Ros, pose: dict[str, float], when: str) -> None:
    gap = diff(pose, ros.wait_settled())
    if gap > SAME_RAD:
        raise CheckFailed(f"the robot moved by {gap:.2f} rad when {when}")
    log(f"the robot stays where it is when {when}")


def press(page, name: str) -> None:
    page.get_by_role("button", name=name, exact=True).first.click()


def start_long_move(ros: Ros, goal: dict[str, float]) -> WebSocket:
    script = WebSocket("127.0.0.1", API_PORT, "/robot/stream", timeout=10)
    client_id = json.loads(script.receive_text())["client_id"]
    script.send_text("acquire")
    ros.wait_for("the script in control", lambda _: ros.active_client == client_id)
    while "refused" not in (reply := json.loads(script.receive_text())):
        pass
    if reply["refused"]:
        raise CheckFailed(f"the script was refused control: {reply['refused']}")
    script.send_binary(struct.pack(f"<IQHH{len(goal)}f", 1, 0, LONG_MOVE_MS, len(goal), *goal.values()))
    return script


def check_two_clients(first, ros: Ros, rest: dict[str, float], move_first_joint, timeout_s: float) -> None:
    started = time.time()
    second = open_second_page(first.context.browser, timeout_s)
    log(f"a second page is open after {time.time() - started:.0f}s")
    move_first_joint()
    ros.wait_for("the first page's move", lambda s: diff(rest, s) > MOVED_RAD)
    pose = ros.wait_settled()
    joint = max(pose, key=lambda name: abs(pose[name] - rest[name]))
    check_shows(second, ros, joint)
    log(f"the second page shows {joint} where the first one moved it")

    press(second, "Control Robot")
    press(second, "Take Control Anyway")
    second.locator(ENABLED_SLIDER).first.wait_for()
    check_stays(ros, pose, "the second page takes control")
    first.locator(ENABLED_SLIDER).first.wait_for(state="detached")
    press(first, "Retake Control")
    first.locator(ENABLED_SLIDER).first.wait_for()
    check_stays(ros, pose, "the first page takes control back")

    script = start_long_move(ros, rest)
    ros.wait_for("the script's long move", lambda s: diff(pose, s) > MOVED_RAD)
    press(second, "Retake Control")
    second.locator(ENABLED_SLIDER).first.wait_for()
    stopped = ros.wait_settled()
    script.close()
    if diff(rest, stopped) < MOVED_RAD or diff(pose, stopped) < SAME_RAD:
        raise CheckFailed(f"the robot did not stop during the script's move: from {pose[joint]:.2f} to "
                          f"{rest[joint]:.2f} rad, {joint} ended at {stopped[joint]:.2f}")
    log(f"the script's move stopped at {stopped[joint]:.2f} rad on its way from {pose[joint]:.2f} to {rest[joint]:.2f}")

    second.close()
    ros.wait_for("control free once the second page is closed", lambda _: ros.active_client == "")
    press(first, "Retake Control")
    first.locator(ENABLED_SLIDER).first.wait_for()
    check_stays(ros, stopped, "the first page takes control after the second one closed")
    log(f"two clients shared the robot in {time.time() - started:.0f}s")
