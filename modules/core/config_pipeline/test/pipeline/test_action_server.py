# Copyright 2026-2027 Lucy Robotics Team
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
    fake._launch_backend = None
    fake._make_reload = lambda *a: action_server.PipelineActionServer._make_reload(
        fake, *a
    )
    fake._active_backend = (
        lambda request: action_server.PipelineActionServer._active_backend(
            fake, request
        )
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


def test_a_build_only_run_never_asks_for_lucyd(server):
    server.fake._lucyd_client.side_effect = LucydError("lucyd is down")
    assert server.execute(build_only=True).success
    server.fake._lucyd_client.assert_not_called()
    assert server.pipeline.call_args.kwargs["reload"] is None


def test_a_dry_run_goes_on_without_lucyd_and_asks_again_next_time(server):
    server.fake._lucyd_client.side_effect = LucydError("lucyd is down")
    assert server.execute(dry_run=True).success
    assert server.pipeline.call_args.kwargs["reload"] is None
    assert server.pipeline.call_args.kwargs["active_backend"] is None
    server.fake._lucyd_client.side_effect = None
    assert server.execute(dry_run=True).success
    assert server.pipeline.call_args.kwargs["reload"] is None
    assert server.pipeline.call_args.kwargs["active_backend"] == "x"


@pytest.mark.parametrize("unit", ["gazebo", "arm.robot@arm", ".stack@arm", "x.stack@"])
def test_a_reload_of_something_else_than_a_stack_is_refused(server, unit):
    server.fake._lucyd_unit = unit
    msg = server.execute()
    assert not msg.success
    assert f"LUCY_LUCYD_UNIT is {unit!r}" in msg.message
    assert "<backend>.stack@<instance>" in msg.message
    server.goal.abort.assert_called_once_with()
    server.pipeline.assert_not_called()


def test_pipeline_sees_the_cancel_request_of_the_goal(server):
    server.execute()
    cancelled = server.pipeline.call_args.kwargs["cancelled"]
    assert not cancelled()
    server.goal.is_cancel_requested = True
    assert cancelled()


@pytest.mark.parametrize(
    "unit, flags, backend",
    [
        ("mujoco.stack@arm", {}, "mujoco"),
        ("gazebo.stack@arm", {"simulation_only": True}, "gazebo"),
        ("gazebo.stack@arm", {"dry_run": True}, "gazebo"),
        ("", {}, None),
    ],
)
def test_the_pipeline_renders_the_backend_it_reloads(server, unit, flags, backend):
    server.fake._lucyd_unit = "auto" if unit else ""

    def resolve():
        server.fake._lucyd_unit = unit
        return MagicMock() if unit else None

    server.fake._lucyd_client.side_effect = resolve
    server.execute(**flags)
    assert server.pipeline.call_args.kwargs["active_backend"] == backend


def test_the_active_backend_is_found_without_the_reload(server):
    server.fake._lucyd_unit = "auto"
    server.fake._make_reload = MagicMock()

    def resolve():
        server.fake._lucyd_unit = "mujoco.stack@arm"

    server.fake._lucyd_client.side_effect = resolve
    assert server.execute().success
    assert server.pipeline.call_args.kwargs["active_backend"] == "mujoco"


@pytest.mark.parametrize("flags", [{}, {"simulation_only": True}, {"dry_run": True}])
def test_without_lucyd_the_backend_of_the_launch_is_rendered(server, flags):
    server.fake._lucyd_unit = ""
    server.fake._launch_backend = "emulator"
    server.fake._lucyd_client.return_value = None
    server.execute(**flags)
    assert server.pipeline.call_args.kwargs["active_backend"] == "emulator"


def test_lucyd_wins_over_the_backend_of_the_launch(server):
    server.fake._launch_backend = "emulator"
    server.execute()
    assert server.pipeline.call_args.kwargs["active_backend"] == "x"


def test_a_stopping_node_cancels_its_run(server):
    server.execute()
    cancelled = server.pipeline.call_args.kwargs["cancelled"]
    server.fake.context.ok.return_value = True
    assert not cancelled()
    server.fake.context.ok.return_value = False
    assert cancelled()
