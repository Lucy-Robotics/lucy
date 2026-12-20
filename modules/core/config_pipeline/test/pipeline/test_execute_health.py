# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_pipeline.core.pipeline import execute
from lucy_config_pipeline.core.pipeline import render_phase
from lucy_config_pipeline.core.pipeline.models import PipelinePaths
from lucy_config_pipeline.core.pipeline.request import PipelineRequest
from lucy_config_pipeline.core.validation import ValidationReport
import pytest

DATA = {
    "boards": {"torso": {"serial_id": "lucytorso", "buses": []}},
    "actuators": [],
}


class Store:
    def get_active_name(self):
        return "default"

    def record_flashed_preset(self, _name):
        return None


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
def flashed(monkeypatch):
    monkeypatch.setattr(execute, "resolve_mapping_input", lambda s, m: ("p", "x: 1"))
    monkeypatch.setattr(execute, "validate_schema", lambda text: dict(DATA))
    monkeypatch.setattr(execute, "urdf_crosscheck", lambda *a: ValidationReport([], []))
    monkeypatch.setattr(execute, "require_firmware_limits", lambda *a: None)
    monkeypatch.setattr(render_phase, "generate_to_dir", lambda *a, **k: None)
    monkeypatch.setattr(render_phase, "ensure_generated", lambda *a: None)
    monkeypatch.setattr(
        execute, "board_build_plan", lambda data, boards: [("torso", "t")]
    )
    monkeypatch.setattr(execute, "run_build_phase", lambda **k: [])
    monkeypatch.setattr(execute, "run_flash_phase", lambda **k: ([], ["torso"]))
    monkeypatch.setattr(execute, "health_wait_seconds", lambda: 3)


def run(paths: PipelinePaths, wait_board_alive, events: list):
    return execute.run_pipeline(
        PipelineRequest(dry_run=False),
        paths=paths,
        config_store=Store(),
        progress=lambda **kw: events.append(kw["phase"]),
        reload=lambda: events.append("reload") or (True, "ok"),
        wait_uptime=None,
        wait_board_alive=wait_board_alive,
        build_timeout_seconds=1,
        log_error=lambda _m: None,
    )


def test_a_flashed_board_is_checked_after_the_reload(paths, flashed):
    events: list = []
    asked: list = []

    def alive(joint: str, timeout: float) -> bool:
        events.append("alive")
        asked.append((joint, timeout))
        return True

    result = run(paths, alive, events)
    assert result.success
    assert asked == [("torso_sensors", 3)]
    assert events.index("reload") < events.index("alive")


def test_a_flashed_board_without_telemetry_fails_the_run_naming_it(paths, flashed):
    result = run(paths, lambda _joint, _timeout: False, [])
    assert not result.success
    assert result.message == "board health check failed"
    assert any("torso" in line for line in result.errors)


def test_without_a_health_waiter_the_run_is_not_blocked(paths, flashed):
    assert run(paths, None, []).success
