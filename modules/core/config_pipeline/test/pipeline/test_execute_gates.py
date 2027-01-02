# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.effective_config import EffectiveConfig
from lucy_config_generator.uncalibrated import UncalibratedError
from lucy_config_pipeline.core.pipeline import backend_stack
from lucy_config_pipeline.core.pipeline import execute
from lucy_config_pipeline.core.pipeline import render_phase
from lucy_config_pipeline.core.pipeline.models import PipelinePaths
from lucy_config_pipeline.core.pipeline.request import PipelineAbort
from lucy_config_pipeline.core.pipeline.request import PipelineRequest
from lucy_config_pipeline.core.validation import ValidationReport
import pytest

CONFIG = EffectiveConfig("p", "x: 1")
DATA = {"boards": {"b1": {}}, "actuators": []}


def request(**flags) -> PipelineRequest:
    return PipelineRequest(**{"dry_run": True, **flags})


class Store:
    def get_active_name(self):
        return "default"


@pytest.fixture
def paths(tmp_path: Path) -> PipelinePaths:
    robot_root = tmp_path / "robot"
    (robot_root / "description").mkdir(parents=True)
    urdf = robot_root / "description" / "robot.urdf.xacro"
    urdf.write_text("<robot/>", encoding="utf-8")
    return PipelinePaths(
        config_dir=tmp_path / "hardware",
        urdf_xacro=urdf,
        base_path=robot_root / "description",
        robot_root=robot_root,
        workspace_src=tmp_path / "src",
    )


@pytest.fixture
def calls(monkeypatch):
    seen = {"generate": [], "stacks": [], "limits": []}
    monkeypatch.setattr(backend_stack, "is_installed", lambda _backend: True)
    monkeypatch.setattr(execute, "resolve_config", lambda *a: CONFIG)
    monkeypatch.setattr(execute, "validate_schema", lambda text: dict(DATA))
    monkeypatch.setattr(execute, "urdf_crosscheck", lambda *a: ValidationReport([], []))
    monkeypatch.setattr(
        render_phase,
        "generate_firmware",
        lambda paths, **kw: seen["generate"].append(kw["config_yaml"]),
    )
    monkeypatch.setattr(
        render_phase,
        "run_backend_stack",
        lambda backend, *a, **kw: seen["stacks"].append((backend, kw)),
    )
    monkeypatch.setattr(
        execute,
        "require_firmware_limits",
        lambda data, boards: seen["limits"].append(boards),
    )
    monkeypatch.setattr(execute, "board_build_plan", lambda data, boards: [])
    return seen


def run(req: PipelineRequest, paths: PipelinePaths, reload=None, active=None):
    errors = []
    return (
        execute.run_pipeline(
            req,
            paths=paths,
            config_store=Store(),
            progress=lambda **_kw: None,
            reload=reload,
            wait_uptime=None,
            build_timeout_seconds=1,
            log_error=errors.append,
            active_backend=active,
        ),
        errors,
    )


def test_missing_urdf_aborts_before_rendering(paths, calls):
    paths.urdf_xacro.unlink()
    result, _ = run(request(), paths)
    assert not result.success
    assert str(paths.urdf_xacro) in result.message
    assert calls["generate"] == []


def test_urdf_crosscheck_errors_abort_validation(paths, calls, monkeypatch):
    monkeypatch.setattr(
        execute, "urdf_crosscheck", lambda *a: ValidationReport(["no joint j9"], [])
    )
    result, _ = run(request(), paths)
    assert not result.success
    assert result.message == "validation failed"
    assert any("no joint j9" in e for e in result.errors)
    assert calls["generate"] == []


def test_uncalibrated_hardware_run_aborts_with_the_missing_joints(
    paths, calls, monkeypatch
):
    def refuse(data, boards):
        raise UncalibratedError("j1 has no physical limits")

    monkeypatch.setattr(execute, "require_firmware_limits", refuse)
    result, _ = run(request(), paths)
    assert not result.success
    assert result.message == "calibration requise"
    assert any("j1 has no physical limits" in e for e in result.errors)
    assert calls["generate"] == []


def test_hardware_run_checks_limits_of_every_board_when_none_selected(paths, calls):
    run(request(), paths)
    assert calls["limits"] == [["b1"]]


def test_simulation_run_skips_the_calibration_gate(paths, calls):
    result, _ = run(request(simulation_only=True), paths)
    assert calls["limits"] == []
    assert result.success
    assert calls["generate"] == []


@pytest.mark.parametrize(
    "flags, active, backends, updates_cache",
    [
        ({"dry_run": True, "simulation_only": True}, None, [], None),
        ({"dry_run": True, "simulation_only": True}, "gazebo", ["gazebo"], False),
        ({"dry_run": True}, None, ["hardware"], False),
        ({"dry_run": True}, "gazebo", ["gazebo", "hardware"], False),
        ({"build_only": True}, None, ["hardware"], False),
        ({"simulation_only": True}, None, [], None),
        ({"simulation_only": True}, "mujoco", ["mujoco"], True),
        ({"simulation_only": True}, "hardware", ["hardware"], True),
        ({}, None, ["hardware"], True),
        ({}, "hardware", ["hardware"], True),
        ({}, "gazebo", ["gazebo", "hardware"], True),
    ],
)
def test_the_backends_a_run_renders(
    paths, calls, flags, active, backends, updates_cache
):
    result, _ = run(PipelineRequest(**flags), paths, lambda: (True, "ok"), active)
    assert result.success, result.message
    assert [backend for backend, _ in calls["stacks"]] == backends
    for _backend, options in calls["stacks"]:
        assert options["config_yaml"] == CONFIG.text
        assert options["updates_cache"] is updates_cache


def test_a_refused_configuration_stops_before_the_firmware_and_the_reload(
    paths, calls, monkeypatch
):
    def refuse(*_args, **_kwargs):
        raise PipelineAbort("refused", [])

    monkeypatch.setattr(render_phase, "run_backend_stack", refuse)
    reloads = []
    result, _ = run(PipelineRequest(), paths, lambda: reloads.append(1))
    assert (result.success, result.message) == (False, "refused")
    assert calls["generate"] == reloads == []


def test_a_failed_reload_fails_the_run(paths, calls):
    result, _ = run(
        PipelineRequest(simulation_only=True), paths, lambda: (False, "offline")
    )
    assert (result.success, result.message) == (False, "offline")
