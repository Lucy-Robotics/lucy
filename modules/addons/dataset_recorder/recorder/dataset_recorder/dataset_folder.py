# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""A LeRobotDataset folder that only ever holds finished episodes."""

from __future__ import annotations

import os
from pathlib import Path
import shutil

from dataset_recorder.arm import MOTORS
from dataset_recorder.arm import ROBOT_TYPE
from dataset_recorder.errors import RecorderError
from lerobot.configs.video import DepthEncoderConfig
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.utils.feature_utils import hw_to_dataset_features

# As lerobot-record does, for each camera.
IMAGE_WRITER_THREADS = 4


def so_follower_features(image_shapes: dict[str, tuple[int, int, int]]) -> dict:
    """The features lerobot-record gives a SO-101 with these cameras."""
    joints = {f"{motor}.pos": float for motor in MOTORS}
    return {
        **hw_to_dataset_features(joints, "action"),
        **hw_to_dataset_features({**joints, **image_shapes}, "observation"),
    }


class DatasetFolder:
    """
    Each episode is written beside the dataset, which it replaces once complete.

    LeRobot's writer only closes its files in finalize(), and rewrites info.json before
    that: killed in between, it would leave every earlier episode of the folder unreadable.
    """

    def __init__(self, folder: Path, features: dict, fps: int) -> None:
        self._folder = folder
        self._next = folder.with_name(f"{folder.name}.recording")
        self._previous = folder.with_name(f"{folder.name}.previous")
        self._features = features
        self._fps = fps
        self._threads = IMAGE_WRITER_THREADS * sum(
            feature["dtype"] == "video" for feature in features.values()
        )
        # keep() was interrupted between its two renames.
        if self._previous.exists() and not folder.exists():
            self._previous.rename(folder)

    def start_episode(self) -> LeRobotDataset:
        """Open the dataset to add one episode to, given back to keep() or drop()."""
        shutil.rmtree(self._next, ignore_errors=True)
        repo_id = f"local/{self._folder.name}"
        # LeRobot checks this encoder without any depth camera, and its 12-bit default
        # is missing from ARM Linux's x265.
        depth_encoder = DepthEncoderConfig(pix_fmt="gray")
        # LeRobot leaves an empty folder behind when asked to read a missing dataset.
        if self._folder.exists() and not any(self._folder.iterdir()):
            self._folder.rmdir()
        if not self._folder.exists():
            return LeRobotDataset.create(
                repo_id,
                self._fps,
                self._features,
                root=self._next,
                robot_type=ROBOT_TYPE,
                image_writer_threads=self._threads,
                depth_encoder=depth_encoder,
            )
        _copy_dataset(self._folder, self._next)
        dataset = LeRobotDataset.resume(
            repo_id,
            root=self._next,
            image_writer_threads=self._threads,
            depth_encoder=depth_encoder,
        )
        self._check_same_recording(dataset)
        return dataset

    def keep(self, dataset: LeRobotDataset) -> None:
        dataset.save_episode()
        dataset.finalize()
        shutil.rmtree(self._previous, ignore_errors=True)
        if self._folder.exists():
            self._folder.rename(self._previous)
        self._next.rename(self._folder)
        shutil.rmtree(self._previous, ignore_errors=True)

    def drop(self, dataset: LeRobotDataset) -> None:
        dataset.clear_episode_buffer()
        dataset.finalize()
        shutil.rmtree(self._next)

    def _check_same_recording(self, dataset: LeRobotDataset) -> None:
        if dataset.fps != self._fps:
            raise RecorderError(f"{self._folder} was recorded at {dataset.fps} fps")
        for name, feature in self._features.items():
            known = dataset.features.get(name)
            if known is None or tuple(known["shape"]) != tuple(feature["shape"]):
                raise RecorderError(f"{self._folder} was recorded without this {name}")
        cameras = set(dataset.meta.camera_keys) - set(self._features)
        if cameras:
            raise RecorderError(f"{self._folder} also needs {', '.join(cameras)}")


def _copy_dataset(source: Path, target: Path) -> None:
    """Copy what LeRobot rewrites, share the finished files through hard links."""
    shutil.copytree(source / "meta", target / "meta")
    shutil.copytree(source / "data", target / "data", copy_function=_link_or_copy)
    for camera in (source / "videos").glob("*"):
        # LeRobot adds the next episode to the camera's last file, in place when its
        # temporary folder is on another disk.
        rewritten = str(max(camera.rglob("file-*")))
        shutil.copytree(
            camera,
            target / "videos" / camera.name,
            copy_function=lambda file, copy, rewritten=rewritten: (
                shutil.copy2 if file == rewritten else _link_or_copy
            )(file, copy),
        )


def _link_or_copy(source: str, target: str) -> None:
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)
