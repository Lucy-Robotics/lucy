# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import json
from unittest.mock import MagicMock

from lucy_config_pipeline.core.pipeline.request import PipelineRequest
from lucy_config_pipeline.core.pipeline.request import PipelineResult
import pytest

pytest.importorskip("rclpy")
pytest.importorskip("lucy_msgs")

from lucy_config_pipeline.ros.pipeline_msgs import feedback_publisher  # noqa: E402,I100
from lucy_config_pipeline.ros.pipeline_msgs import request_from_goal  # noqa: E402
from lucy_config_pipeline.ros.pipeline_msgs import result_to_msg  # noqa: E402
from lucy_config_pipeline.ros.reload_client import make_lucyd_reload  # noqa: E402
from lucy_config_pipeline.ros.reload_client import reload_without_lucyd  # noqa: E402
from lucy_msgs.action import ConfigurePipeline  # noqa: E402


def test_goal_fields_become_the_pipeline_request():
    goal = ConfigurePipeline.Goal()
    goal.mapping_file = "m.yaml"
    goal.boards_to_flash = ["b1", "b2"]
    goal.dry_run = True
    goal.build_only = True
    goal.simulation_only = True
    assert request_from_goal(goal) == PipelineRequest(
        mapping_file="m.yaml",
        boards_to_flash=("b1", "b2"),
        dry_run=True,
        build_only=True,
        simulation_only=True,
    )


def test_pipeline_result_becomes_the_result_message():
    msg = result_to_msg(
        PipelineResult(
            success=True,
            message="done",
            config_name="default",
            boards_flashed=["b1"],
            errors=["e1"],
        )
    )
    assert msg.success is True
    assert msg.message == "done"
    assert msg.config_name == "default"
    assert list(msg.boards_flashed) == ["b1"]
    assert list(msg.errors) == ["e1"]


def test_aborted_result_keeps_the_flashed_boards_and_the_errors():
    msg = result_to_msg(
        PipelineResult(
            message="flash failed",
            boards_flashed=["a"],
            errors=["b failed", "c failed"],
        )
    )
    assert (msg.success, msg.message) == (False, "flash failed")
    assert list(msg.boards_flashed) == ["a"]
    assert list(msg.errors) == ["b failed", "c failed"]


def test_progress_is_published_as_clamped_feedback_with_json_detail():
    goal_handle = MagicMock()
    feedback_publisher(goal_handle)(
        phase="flash", progress=1.234, detail="go", board="b1"
    )
    fb = goal_handle.publish_feedback.call_args.args[0]
    assert (fb.phase, fb.board, fb.progress) == ("flash", "b1", 1.0)
    assert json.loads(fb.detail) == {
        "phase": "flash",
        "board": "b1",
        "progress": 1.0,
        "message": "go",
    }


def test_lucyd_reload_announces_its_phase_before_an_early_cancel():
    seen: list[dict] = []
    client = MagicMock()
    reload = make_lucyd_reload(
        client,
        unit="x.stack@i",
        progress=lambda **kw: seen.append(kw),
        cancelled=lambda: True,
    )
    assert reload() == (False, "reload cancelled")
    client.restart.assert_not_called()
    assert [s["phase"] for s in seen] == ["reload"]


def test_a_reload_without_lucyd_fails_and_says_what_it_needs():
    ok, message = reload_without_lucyd()
    assert not ok
    assert "lucyd" in message
