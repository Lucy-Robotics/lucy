# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""An episode as LeRobot frames, one every 1/fps second."""

from __future__ import annotations

from collections.abc import Iterator
import itertools
from threading import Event
import time

import cv2
from dataset_recorder.arm import Arm
from dataset_recorder.errors import RecorderError
from dataset_recorder.live_robot import LiveRobot
import numpy as np

# What LeRobot's cameras tolerate before they report a frame as too old.
MAX_AGE_S = 0.5


def frames(
    robot: LiveRobot, arm: Arm, fps: int, start: float, stop: Event
) -> Iterator[dict]:
    """
    Yield the frames from `start` until `stop` is set.

    Each holds the newest values that had arrived at its own time, so a slow disk delays
    the frames without shifting them: a faster source loses samples, a slower one repeats.
    """
    ended = None
    for index in itertools.count():
        due = start + index / fps
        if ended is None and stop.wait(max(0.0, due - time.monotonic())):
            ended = time.monotonic()
        if ended is not None and due > ended:
            return
        robot.check()
        yield frame_at(robot, arm, due)


def frame_at(robot: LiveRobot, arm: Arm, moment: float) -> dict:
    measured = robot.measured.at(moment, MAX_AGE_S)
    # No age limit: the controller holds its last target until the next one.
    commanded = robot.commanded.at(moment)
    return {
        "observation.state": np.array(arm.to_lerobot(measured), np.float32),
        "action": np.array(arm.to_lerobot(commanded), np.float32),
        **{
            f"observation.images.{name}": decoded(images.at(moment, MAX_AGE_S), name)
            for name, images in robot.images.items()
        },
    }


def decoded(jpeg: bytes, camera: str) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR_RGB)
    if image is None:
        raise RecorderError(f"camera {camera} sent an image that cannot be read")
    return image
