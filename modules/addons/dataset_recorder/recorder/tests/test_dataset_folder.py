# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import multiprocessing
import os
import signal

from dataset_recorder.arm import MOTORS
from dataset_recorder.dataset_folder import DatasetFolder
from dataset_recorder.dataset_folder import so_follower_features
from dataset_recorder.errors import RecorderError
from lerobot.datasets.lerobot_dataset import LeRobotDataset
import numpy as np
import pytest

FPS = 10
FRAMES = 5
SHAPE = (64, 64, 3)


def open_folder(path, shape=SHAPE, fps=FPS):
    return DatasetFolder(path, so_follower_features({"front": shape}), fps)


def add_frames(dataset, value):
    for _ in range(FRAMES):
        joints = np.full(len(MOTORS), value, np.float32)
        dataset.add_frame(
            {
                "observation.state": joints,
                "action": joints + 1,
                "observation.images.front": np.full(SHAPE, value, np.uint8),
                "task": "wave",
            }
        )


def record(path, value):
    folder = open_folder(path)
    dataset = folder.start_episode()
    add_frames(dataset, value)
    folder.keep(dataset)


def load(path):
    return LeRobotDataset("local/wave", root=path, video_backend="pyav")


def finished_files(path):
    files = [p for kind in ("data", "videos") for p in (path / kind).rglob("file-*")]
    return {p.relative_to(path): p.read_bytes() for p in files}


def killed_while_saving(path):
    """What a power cut would do: LeRobot has counted the episode, not closed its files."""
    folder = open_folder(path)
    dataset = folder.start_episode()
    add_frames(dataset, 90)
    dataset.finalize = lambda: os.kill(os.getpid(), signal.SIGKILL)
    folder.keep(dataset)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "wave"


def test_kept_episodes_are_read_back_by_lerobot(path):
    record(path, 10)
    record(path, 200)
    dataset = load(path)
    assert (dataset.num_episodes, dataset.num_frames) == (2, 2 * FRAMES)
    last = dataset[2 * FRAMES - 1]
    assert (int(last["episode_index"]), last["task"]) == (1, "wave")
    assert last["observation.state"].tolist() == [200.0] * len(MOTORS)
    assert last["action"].tolist() == [201.0] * len(MOTORS)
    assert float(last["observation.images.front"].mean()) * 255 == pytest.approx(200, 3)


def test_an_arm_is_recorded_without_any_camera(path):
    for value in (10, 200):
        folder = DatasetFolder(path, so_follower_features({}), FPS)
        dataset = folder.start_episode()
        joints = np.full(len(MOTORS), value, np.float32)
        dataset.add_frame(
            {"observation.state": joints, "action": joints, "task": "wave"}
        )
        folder.keep(dataset)
    dataset = load(path)
    assert (dataset.num_episodes, dataset.meta.camera_keys) == (2, [])
    assert dataset[1]["action"].tolist() == [200.0] * len(MOTORS)


def test_an_empty_folder_is_a_new_dataset(path):
    path.mkdir()
    record(path, 10)
    assert load(path).num_episodes == 1


def test_a_new_episode_never_rewrites_the_finished_files(path):
    # An episode being recorded shares them with the dataset through hard links.
    record(path, 10)
    before = finished_files(path)
    record(path, 200)
    after = finished_files(path)
    assert before and before.items() < after.items()


def test_a_video_rewritten_in_place_spares_the_finished_one(path):
    record(path, 10)
    before = finished_files(path)
    open_folder(path).start_episode()
    for video in path.with_name("wave.recording").rglob("*.mp4"):
        video.write_bytes(b"cut short")
    assert finished_files(path) == before


def test_a_dropped_episode_leaves_no_trace(path):
    record(path, 10)
    folder = open_folder(path)
    dataset = folder.start_episode()
    add_frames(dataset, 90)
    folder.drop(dataset)
    assert load(path).num_episodes == 1
    assert [p.name for p in path.parent.iterdir()] == ["wave"]


@pytest.mark.skipif(not hasattr(signal, "SIGKILL"), reason="needs SIGKILL")
def test_a_kill_while_saving_keeps_the_finished_episodes(path):
    record(path, 10)
    before = finished_files(path)
    saving = multiprocessing.get_context("spawn").Process(
        target=killed_while_saving, args=(path,)
    )
    saving.start()
    saving.join()
    assert saving.exitcode == -signal.SIGKILL
    assert finished_files(path) == before
    assert load(path).num_episodes == 1
    record(path, 200)
    assert load(path).num_episodes == 2


def test_a_folder_lost_between_two_renames_is_found_again(path):
    record(path, 10)
    path.rename(path.with_name("wave.previous"))
    open_folder(path)
    assert load(path).num_episodes == 1


@pytest.mark.parametrize("change", [{"fps": 20}, {"shape": (32, 32, 3)}])
def test_a_folder_recorded_differently_is_refused(path, change):
    record(path, 10)
    with pytest.raises(RecorderError, match="was recorded"):
        open_folder(path, **change).start_episode()
