# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Record what the robot does as a LeRobotDataset, one episode at a time."""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
import os
import re
import sys
from threading import Event
import time

from dataset_recorder.arm import active_arm
from dataset_recorder.arm import Arm
from dataset_recorder.dataset_folder import DatasetFolder
from dataset_recorder.dataset_folder import so_follower_features
from dataset_recorder.errors import RecorderError
from dataset_recorder.frames import decoded
from dataset_recorder.frames import frames
from dataset_recorder.live_robot import check_addon_enabled
from dataset_recorder.live_robot import LiveRobot
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lucy_config_generator.data_dir import lucy_data_dir

DATASETS = lucy_data_dir() / "datasets"


def dataset_name(text: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise argparse.ArgumentTypeError("use letters, digits, - and _ only")
    return text


def frame_rate(text: str) -> int:
    if not text.isdecimal() or int(text) == 0:
        raise argparse.ArgumentTypeError("use a whole number above 0")
    return int(text)


def camera(text: str) -> tuple[str, str]:
    name, _, topic = text.partition("=")
    if not re.fullmatch(r"[A-Za-z0-9_]+", name) or not topic.startswith("/"):
        raise argparse.ArgumentTypeError("write it as front=/ext_camera/jpg")
    return name, topic


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="record", description=__doc__)
    parser.add_argument(
        "name", type=dataset_name, help=f"folder in {DATASETS}; continued if it exists"
    )
    parser.add_argument("--task", required=True, help="what the robot does, in words")
    parser.add_argument(
        "--camera",
        type=camera,
        action="append",
        default=[],
        metavar="NAME=TOPIC",
        help="a sensor_msgs/CompressedImage topic to record; repeat for more cameras",
    )
    parser.add_argument("--fps", type=frame_rate, default=30)
    return parser.parse_args()


def wait_until_ready(robot: LiveRobot) -> None:
    said = None
    while missing := robot.missing():
        if missing != said:
            print(f"waiting for {', '.join(missing)}", flush=True)
            said = missing
        time.sleep(0.1)


def fill(dataset: LeRobotDataset, episode: Iterable[dict], task: str) -> int:
    """Add the frames of an episode until it ends or a source is lost."""
    count = 0
    try:
        for frame in episode:
            dataset.add_frame({**frame, "task": task})
            count += 1
    except RecorderError as error:
        print(f"the episode ends here: {error}", flush=True)
    return count


def record_episode(
    robot: LiveRobot, arm: Arm, folder: DatasetFolder, args: argparse.Namespace
) -> None:
    dataset = folder.start_episode()
    stop = Event()
    episode = frames(robot, arm, args.fps, time.monotonic(), stop)
    try:
        with ThreadPoolExecutor(1) as pool:
            filling = pool.submit(fill, dataset, episode, args.task)
            try:
                answer = input("recording. Enter: stop and keep, d: stop and drop > ")
            finally:
                stop.set()
    except (EOFError, KeyboardInterrupt):
        folder.drop(dataset)
        raise
    count = filling.result()
    if answer.strip() or not count:
        folder.drop(dataset)
        print("dropped", flush=True)
        return
    folder.keep(dataset)
    print(f"kept, {count} frames, {count / args.fps:.1f} s", flush=True)


def run(args: argparse.Namespace) -> None:
    arm = active_arm(os.environ.get("LUCY_ROBOT_PACKAGE", "so_arm101_urdf"))
    api = f"ws://127.0.0.1:{os.environ.get('PORT_API') or 9180}"
    check_addon_enabled(api)
    robot = LiveRobot(api, arm.command_topic, dict(args.camera))
    wait_until_ready(robot)
    shapes = {
        name: decoded(images.at(time.monotonic()), name).shape
        for name, images in robot.images.items()
    }
    path = DATASETS / args.name
    folder = DatasetFolder(path, so_follower_features(shapes), args.fps)
    print(f"recording into {path}", flush=True)
    while input("Enter: start an episode, q: quit > ").strip() != "q":
        wait_until_ready(robot)
        record_episode(robot, arm, folder, args)


def main() -> None:
    try:
        run(parse_args())
    except RecorderError as error:
        sys.exit(f"record: {error}")
    except (EOFError, KeyboardInterrupt):
        print("\nstopped, the episodes kept so far are complete", flush=True)


if __name__ == "__main__":
    main()
