# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

from lucy_config_pipeline.core.pipeline.request import PipelineResult
import pytest

pytest.importorskip("rclpy")
pytest.importorskip("lucy_msgs")

from lucy_config_pipeline.ros import action_server  # noqa: E402,I100
from lucy_config_pipeline.ros.lucyd_client import LucydError  # noqa: E402
from lucy_msgs.action import ConfigurePipeline  # noqa: E402


@pytest.fixture
def server(monkeypatch):
    fake = MagicMock(_busy_lock=threading.Lock(), _busy=True, _lucyd_unit="x.stack@i")
    fake._make_reload = lambda *a: action_server.PipelineActionServer._make_reload(
        fake, *a
    )
    pipeline = MagicMock(return_value=PipelineResult(success=True))
    monkeypatch.setattr(action_server, "run_pipeline", pipeline)
    monkeypatch.setattr(action_server, "make_wait_uptime", MagicMock())
    goal = MagicMock(is_cancel_requested=False)

    def execute(**flags):
        goal.request = ConfigurePipeline.Goal(**flags)
        return action_server.PipelineActionServer._execute(fake, goal)

    return SimpleNamespace(fake=fake, pipeline=pipeline, goal=goal, execute=execute)


@pytest.mark.parametrize(
    "result, ending",
    [
        (PipelineResult(success=True), "succeed"),
        (PipelineResult(boards_flashed=["a"], errors=["b failed"]), "abort"),
        (PipelineResult(cancelled=True, boards_flashed=["a"]), "canceled"),
    ],
)
def test_goal_ends_in_the_state_of_the_pipeline_result(server, result, ending):
    server.pipeline.return_value = result
    server.goal.is_cancel_requested = True
    msg = server.execute()
    for state in ("succeed", "abort", "canceled"):
        assert getattr(server.goal, state).call_count == (state == ending)
    assert msg.success is result.success
    assert list(msg.boards_flashed) == result.boards_flashed
    assert list(msg.errors) == result.errors
    assert server.fake._busy is False


@pytest.mark.parametrize("flags", [{}, {"simulation_only": True}])
def test_unreachable_lucyd_aborts_a_reloading_run_before_the_pipeline(server, flags):
    server.fake._lucyd_client.side_effect = LucydError("lucyd is down")
    msg = server.execute(**flags)
    assert (msg.success, msg.message) == (False, "lucyd is down")
    server.goal.abort.assert_called_once_with()
    server.pipeline.assert_not_called()


@pytest.mark.parametrize("flags", [{"dry_run": True}, {"build_only": True}])
def test_runs_without_a_reload_never_ask_for_lucyd(server, flags):
    server.fake._lucyd_client.side_effect = LucydError("lucyd is down")
    assert server.execute(**flags).success
    server.fake._lucyd_client.assert_not_called()
    assert server.pipeline.call_args.kwargs["reload"] is None


def test_pipeline_sees_the_cancel_request_of_the_goal(server):
    server.execute()
    cancelled = server.pipeline.call_args.kwargs["cancelled"]
    assert not cancelled()
    server.goal.is_cancel_requested = True
    assert cancelled()
