# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import run_folder
from lucy_config_generator.publish import PublishedFiles
from lucy_config_generator.publish import STAMP_FILE
from lucy_config_generator.stack_command import StackRequest
import pytest
import yaml


@pytest.fixture
def request_(tmp_path):
    run_dir = tmp_path / "run" / "arm"
    return StackRequest(tmp_path / "arm_urdf", run_dir, tmp_path, "robot: new\n")


@pytest.fixture
def generated(tmp_path):
    folder = tmp_path / "generated"
    folder.mkdir()
    (folder / "controllers.yaml").write_text("controller_manager: {}\n", "utf-8")
    (folder / STAMP_FILE).write_text("one\n", encoding="utf-8")
    return PublishedFiles(folder, folder / "source.yaml", None, stamp="one")


def _texts(folder: Path) -> dict[str, str]:
    return {path.name: path.read_text("utf-8") for path in folder.iterdir()}


@pytest.mark.parametrize("use_sim_time", [False, True])
def test_robot_state_publisher_reads_the_urdf_of_the_run_folder(tmp_path, use_sim_time):
    run_folder.write_rsp_params(tmp_path, use_sim_time=use_sim_time)
    text = (tmp_path / run_folder.RSP_YAML).read_text(encoding="utf-8")
    params = yaml.safe_load(text)["robot_state_publisher"]["ros__parameters"]
    assert params["use_sim_time"] is use_sim_time


def test_a_control_stack_fills_the_run_folder(request_, generated, monkeypatch):
    monkeypatch.setattr(
        run_folder,
        "write_robot_urdf",
        lambda _root, _files, xacro, output: output.write_text(xacro, "utf-8"),
    )
    run_folder.write_control_stack(request_, generated, "some.xacro")
    texts = _texts(request_.run_dir)
    assert sorted(texts) == [
        "controllers.yaml",
        "robot.urdf",
        "rsp.yaml",
        "source.yaml",
    ]
    assert texts["robot.urdf"] == "some.xacro"
    assert texts["controllers.yaml"] == "controller_manager: {}\n"
    assert texts["source.yaml"] == "robot: new\n"


@pytest.fixture
def previous(request_):
    request_.run_dir.mkdir(parents=True)
    for name in ("robot.urdf", "controllers.yaml", "rsp.yaml", "source.yaml"):
        (request_.run_dir / name).write_text("previous\n", encoding="utf-8")
    return _texts(request_.run_dir)


def test_a_failure_keeps_the_previous_files(request_, generated, previous):
    with pytest.raises(RuntimeError, match="no urdf"):
        with run_folder.staged_run_folder(request_, generated, use_sim_time=False):
            raise RuntimeError("no urdf")
    assert _texts(request_.run_dir) == previous


def test_files_of_another_configuration_are_not_mixed_in(request_, generated, previous):
    with pytest.raises(RuntimeError, match="another configuration"):
        with run_folder.staged_run_folder(request_, generated, use_sim_time=False):
            (generated.folder / STAMP_FILE).write_text("two\n", encoding="utf-8")
    assert _texts(request_.run_dir) == previous


def test_the_other_files_of_the_run_folder_stay(request_, generated, previous):
    segment = request_.run_dir / "shm" / "arm.shm"
    segment.parent.mkdir()
    segment.write_text("live", encoding="utf-8")
    with run_folder.staged_run_folder(request_, generated, use_sim_time=False):
        pass
    assert segment.read_text(encoding="utf-8") == "live"
    assert (request_.run_dir / "source.yaml").read_text("utf-8") == "robot: new\n"
