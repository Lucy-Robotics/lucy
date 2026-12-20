# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from threading import Event
import time
from types import SimpleNamespace

import cv2
from dataset_recorder.errors import RecorderError
from dataset_recorder.frames import frames
from dataset_recorder.samples import Samples
import numpy as np
import pytest

FPS = 10
ARM = SimpleNamespace(to_lerobot=lambda positions: [positions["Elbow"]])


def picture(grey):
    return cv2.imencode(".jpg", np.full((16, 16, 3), grey, np.uint8))[1].tobytes()


@pytest.fixture
def robot():
    return SimpleNamespace(
        measured=Samples("joints"),
        commanded=Samples("commands"),
        images={"front": Samples("camera front")},
        check=lambda: None,
    )


def recorded(robot, start, duration):
    """The frames of an episode that lasted from start, already over."""
    stop = Event()
    stop.set()
    return list(frames(robot, ARM, FPS, time.monotonic() - duration, stop))


def feed(robot, start, duration):
    """Joints at 100 Hz, images at 5 Hz, and a single command before the start."""
    robot.commanded.add({"Elbow": 7.0}, start - 2)
    for step in range(int(duration * 100) + 1):
        robot.measured.add({"Elbow": float(step)}, start + step / 100)
    for step in range(int(duration * 5) + 1):
        robot.images["front"].add(picture(step * 20), start + step / 5)


def test_each_frame_holds_what_had_arrived_at_its_time(robot):
    start = time.monotonic() - 1.05
    feed(robot, start, 1.0)
    episode = recorded(robot, start, 1.05)
    assert len(episode) == 11
    states = [float(frame["observation.state"][0]) for frame in episode]
    assert states == pytest.approx([i * 100 / FPS for i in range(11)], abs=1)


def test_a_slower_camera_is_repeated_and_a_held_command_too(robot):
    start = time.monotonic() - 0.95
    feed(robot, start, 0.9)
    episode = recorded(robot, start, 0.95)
    greys = [int(frame["observation.images.front"][0, 0, 0]) for frame in episode]
    assert len(episode) == 10 and len(set(greys)) == 5
    assert {float(frame["action"][0]) for frame in episode} == {7.0}


def test_a_silent_camera_ends_the_episode(robot):
    start = time.monotonic() - 2.0
    feed(robot, start, 2.0)
    robot.images["front"] = Samples("camera front")
    robot.images["front"].add(picture(0), start)
    with pytest.raises(RecorderError, match="camera front stopped arriving"):
        recorded(robot, start, 2.0)
