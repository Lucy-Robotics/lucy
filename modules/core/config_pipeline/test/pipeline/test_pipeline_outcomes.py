# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import subprocess

from lucy_config_pipeline.core.pipeline import build
from lucy_config_pipeline.core.pipeline import execute
from lucy_config_pipeline.core.pipeline import flash
from lucy_config_pipeline.core.pipeline import render_phase
from lucy_config_pipeline.core.pipeline.models import PipelinePaths
from lucy_config_pipeline.core.pipeline.request import PipelineRequest
from lucy_config_pipeline.core.validation import ValidationReport
from lucy_config_store.store import ConfigStore
import pytest

FULL_RUN = ["cache", "tables", "build a", "build b", "flash a", "flash b", "reload"]


class Rig:
    def __init__(self, root: Path):
        self.serials = {"a": "SERA", "b": "SERB"}
        self.events: list[str] = []
        self.failing: set[str] = set()
        self.cancel_on = ""
        self.reload_answer = (True, "ok")
        self.usb_ready: Callable[[str], bool] = lambda _serial: True
        self.uptime: Callable[[str, float], bool] = lambda _topic, _timeout: True
        self.feedback: list[dict] = []
        self.feedback_failing_on = ""
        self.build_dir = root / "src" / "fw" / "build"
        self.build_dir.mkdir(parents=True)
        (self.build_dir / "CMakeCache.txt").touch()
        self.paths = PipelinePaths(
            config_dir=root / "hardware",
            urdf_xacro=root / "robot.urdf.xacro",
            base_path=root,
            robot_root=root,
            workspace_src=root / "src",
        )
        self.paths.urdf_xacro.touch()
        store = self.store()
        store.write_named_yaml("mine", "version: 1\n")
        store.activate("mine")
        store._update_active_meta(flashed_name="old", flashed_at="earlier")

    def store(self) -> ConfigStore:
        return ConfigStore(self.paths.config_dir)

    def marker(self) -> tuple[str, bool]:
        return self.store().get_flashed_name(), bool(self.store().get_flashed_at())

    def data(self) -> dict:
        return {
            "firmware": {"source_dir": "fw", "build_dir": "build"},
            "boards": {
                board: {"firmware_target": board, "serial_id": serial}
                for board, serial in self.serials.items()
            },
        }

    def record(self, event: str) -> None:
        self.events.append(event)
        if event in self.failing:
            raise RuntimeError(f"{event} broke")

    def build_command(self, *, cmd: list[str], board: str, **_kwargs) -> None:
        self.record(f"build {board}" if cmd[0] == "make" else cmd[0])
        (self.build_dir / f"{board}.uf2").touch()

    def flash_command(self, *, board: str, **_kwargs) -> None:
        assert self.marker() == ("", False), "marker still set during a write"
        self.record(f"flash {board}")

    def progress(self, **kwargs) -> None:
        self.feedback.append(kwargs)
        if self.feedback_failing_on and self.feedback_failing_on in kwargs["detail"]:
            raise RuntimeError("feedback lost")

    def reload(self) -> tuple[bool, str]:
        self.progress(phase="reload", progress=0.0, detail="restarting")
        self.record("reload")
        return self.reload_answer

    def run(self, **flags):
        return execute.run_pipeline(
            PipelineRequest(**flags),
            paths=self.paths,
            config_store=self.store(),
            progress=self.progress,
            reload=self.reload,
            wait_uptime=lambda topic, timeout: self.uptime(topic, timeout),
            build_timeout_seconds=1,
            log_error=lambda _msg: None,
            cancelled=lambda: self.cancel_on in self.events,
        )


@pytest.fixture
def rig(tmp_path, monkeypatch) -> Rig:
    rig = Rig(tmp_path)

    def no_command(*_args, **_kwargs):
        raise AssertionError("a test tried to run a real command")

    monkeypatch.setattr(subprocess, "Popen", no_command)
    monkeypatch.setenv("LUCY_PIPELINE_FLASH_POST_LOAD_DELAY_SEC", "0")
    monkeypatch.setattr(execute, "validate_schema", lambda _text: rig.data())
    monkeypatch.setattr(execute, "urdf_crosscheck", lambda *a: ValidationReport([], []))
    monkeypatch.setattr(execute, "require_firmware_limits", lambda *a: None)
    monkeypatch.setattr(render_phase, "generate_to_dir", lambda *a, **k: None)
    monkeypatch.setattr(
        render_phase, "ensure_generated_from", lambda *a: rig.record("cache")
    )
    monkeypatch.setattr(
        render_phase, "install_firmware_outputs", lambda *a: rig.record("tables")
    )
    monkeypatch.setattr(build, "_run_command", rig.build_command)
    monkeypatch.setattr(flash, "_run_command", rig.flash_command)
    monkeypatch.setattr(
        flash, "_wait_for_usb_serial", lambda serial, _timeout: rig.usb_ready(serial)
    )
    return rig


def test_hardware_apply_runs_every_phase_once_and_records_the_flash(rig):
    result = rig.run()
    assert (result.success, result.message) == (True, "pipeline completed")
    assert result.boards_flashed == ["a", "b"]
    assert rig.events == FULL_RUN
    assert rig.marker() == ("mine", True)
    assert rig.store().get_active_name() == "mine"


@pytest.mark.parametrize(
    "flags, serials, events, message",
    [
        ({"dry_run": True}, None, [], "pipeline completed"),
        (
            {"dry_run": True, "simulation_only": True, "build_only": True},
            None,
            [],
            "pipeline completed",
        ),
        (
            {"build_only": True},
            None,
            ["tables", "build a", "build b"],
            "pipeline completed",
        ),
        ({"simulation_only": True}, None, ["cache", "reload"], "pipeline completed"),
        (
            {"build_only": True},
            {"a": "", "b": ""},
            ["tables"],
            "pipeline completed, build skipped for a, b: "
            "all selected boards have empty serial_id",
        ),
        (
            {},
            {"a": "", "b": ""},
            ["cache", "tables", "reload"],
            "pipeline completed, build and flash skipped for a, b: "
            "all selected boards have empty serial_id",
        ),
        (
            {},
            {"linux_arm": ""},
            ["cache", "tables", "reload"],
            "pipeline completed, build and flash skipped for linux_arm: "
            "Linux host firmware (linux_arm)",
        ),
    ],
)
def test_runs_without_a_flash_have_only_their_own_effects(
    rig, flags, serials, events, message
):
    rig.serials = serials or rig.serials
    result = rig.run(**flags)
    assert (result.success, result.message) == (True, message)
    assert result.boards_flashed == []
    assert rig.events == events
    assert rig.marker() == ("old", True)


def test_build_only_with_simulation_only_is_refused_before_any_effect(rig):
    result = rig.run(build_only=True, simulation_only=True)
    assert not result.success
    assert "build_only" in result.message and "simulation_only" in result.message
    assert result.errors
    assert rig.events == rig.feedback == []


@pytest.mark.parametrize("flags", [{}, {"build_only": True}])
def test_one_failed_build_stops_before_any_flash_or_reload(rig, flags):
    rig.failing = {"build b"}
    result = rig.run(**flags)
    assert (result.success, result.message) == (False, "build failed")
    assert "build failed for boards: b" in result.errors[0]
    assert rig.events[-2:] == ["build a", "build b"]
    assert result.boards_flashed == []
    assert rig.marker() == ("old", True)


def test_board_without_a_serial_that_cannot_build_does_not_block_the_others(rig):
    rig.serials["b"] = ""
    rig.failing = {"build b"}
    result = rig.run()
    assert (result.success, result.boards_flashed) == (True, ["a"])
    assert rig.events == ["cache", "tables", "build a", "flash a", "reload"]


def test_build_only_builds_the_boards_without_a_serial_too(rig):
    rig.serials["b"] = ""
    assert rig.run(build_only=True).success
    assert rig.events == ["tables", "build a", "build b"]


def test_failed_firmware_configuration_names_the_boards(rig):
    (rig.build_dir / "CMakeCache.txt").unlink()
    rig.failing = {"cmake"}
    result = rig.run()
    assert not result.success
    assert "build failed for boards: a, b" in result.errors[0]
    assert "cmake broke" in result.message
    assert rig.events[-1] == "cmake"


def test_failed_flash_keeps_the_confirmed_board_and_skips_the_reload(rig):
    rig.failing = {"flash b"}
    result = rig.run()
    assert (result.success, result.message) == (False, "flash failed")
    assert result.boards_flashed == ["a"]
    assert len(result.errors) == 1
    assert "flash failed for board b: flash b broke" in result.errors[0]
    assert rig.events == FULL_RUN[:-1]
    assert rig.marker() == ("", False)


def test_board_without_an_answer_is_a_failure_naming_it(rig, monkeypatch):
    def only_a(*, before_write, on_confirmed, **_kwargs):
        before_write()
        on_confirmed("a")
        return [], ["a"]

    monkeypatch.setattr(execute, "run_flash_phase", only_a)
    result = rig.run()
    assert (result.success, result.message) == (False, "flash not confirmed")
    assert result.boards_flashed == ["a"]
    assert "flash not confirmed for board b" in result.errors[0]
    assert "reload" not in rig.events
    assert rig.marker() == ("", False)


def test_exception_after_a_confirmed_board_keeps_it_and_names_the_others(rig):
    rig.feedback_failing_on = "flash completed for a"
    result = rig.run()
    assert not result.success
    assert "feedback lost" in result.message
    assert result.boards_flashed == ["a"]
    assert "flash failed for board a" not in " ".join(result.errors)
    assert "flash not confirmed for board b" in result.errors[-1]
    assert rig.events[-1] == "flash a"
    assert rig.marker() == ("", False)


@pytest.mark.parametrize("silent", ["usb_ready", "uptime"])
def test_silence_after_a_write_is_reported_as_not_confirmed(rig, silent):
    setattr(rig, silent, lambda *_args: False)
    result = rig.run(boards_to_flash=("a",))
    assert (result.success, result.message) == (False, "flash not confirmed")
    assert "flash not confirmed for board a: firmware was sent" in result.errors[0]
    assert result.boards_flashed == []
    assert rig.marker() == ("", False)


def test_successful_partial_selection_leaves_the_marker_empty(rig):
    result = rig.run(boards_to_flash=("a",))
    assert result.success
    assert result.boards_flashed == ["a"]
    assert rig.events == ["cache", "tables", "build a", "flash a", "reload"]
    assert rig.marker() == ("", False)


def test_board_without_a_serial_is_named_and_does_not_block_the_marker(rig):
    rig.serials["b"] = ""
    result = rig.run()
    assert result.success
    assert result.message == "pipeline completed, not flashed without a serial_id: b"
    assert result.boards_flashed == ["a"]
    assert "skip flash for b: no serial_id" in [f["detail"] for f in rig.feedback]
    assert rig.marker() == ("mine", True)


def test_selecting_every_flashable_board_records_the_flash(rig):
    rig.serials["b"] = ""
    assert rig.run(boards_to_flash=("a",)).success
    assert rig.marker() == ("mine", True)


def test_missing_firmware_image_fails_without_clearing_the_marker(rig, monkeypatch):
    monkeypatch.setattr(execute, "run_build_phase", lambda **_kwargs: [])
    result = rig.run()
    assert (result.success, result.message) == (False, "flash failed")
    assert len(result.errors) == 2
    assert "missing UF2" in result.errors[0]
    assert rig.marker() == ("old", True)


def test_board_is_not_written_when_the_marker_cannot_be_cleared(rig, monkeypatch):
    def refuse(_store):
        raise OSError("disk full")

    monkeypatch.setattr(ConfigStore, "clear_flashed_preset", refuse)
    result = rig.run()
    assert not result.success
    assert "disk full" in result.errors[0]
    assert "flash a" not in rig.events


@pytest.mark.parametrize("raising", [False, True])
def test_reload_failure_after_a_flash_keeps_the_flash_and_its_marker(rig, raising):
    rig.reload_answer = (False, "stack is down")
    rig.failing = {"reload"} if raising else set()
    result = rig.run()
    reason = "reload broke" if raising else "stack is down"
    assert not result.success
    assert result.message == f"flash done for a, b, but the reload failed: {reason}"
    assert reason in result.errors[0]
    assert result.boards_flashed == ["a", "b"]
    assert rig.events == FULL_RUN
    assert rig.marker() == ("mine", True)


@pytest.mark.parametrize(
    "cancel_on, message, flashed, marker",
    [
        ("", "pipeline cancelled before validate", [], ("old", True)),
        ("tables", "pipeline cancelled before build", [], ("old", True)),
        ("build a", "pipeline cancelled before building b", [], ("old", True)),
        ("build b", "pipeline cancelled before flash", [], ("old", True)),
        (
            "flash a",
            "pipeline cancelled before flashing b, boards already flashed: a",
            ["a"],
            ("", False),
        ),
        (
            "flash b",
            "pipeline cancelled before reload, boards already flashed: a, b",
            ["a", "b"],
            ("mine", True),
        ),
    ],
)
def test_cancel_finishes_the_running_step_and_starts_no_other(
    rig, cancel_on, message, flashed, marker
):
    rig.cancel_on = cancel_on
    if not cancel_on:
        rig.events.append("")
    result = rig.run()
    assert (result.success, result.cancelled) == (False, True)
    assert result.message == message
    assert result.boards_flashed == flashed
    assert rig.events[-1] == cancel_on
    assert "reload" not in [f["phase"] for f in rig.feedback]
    assert rig.marker() == marker


def test_cancel_after_the_last_flash_ignores_trailing_boards_without_a_serial(rig):
    rig.serials["b"] = ""
    rig.cancel_on = "flash a"
    result = rig.run()
    assert result.cancelled
    assert result.message.startswith("pipeline cancelled before reload")
    assert rig.marker() == ("mine", True)


@pytest.mark.parametrize("step", ["build", "flash"])
def test_cancel_keeps_the_failures_already_seen(rig, step):
    rig.failing = {f"{step} a"}
    rig.cancel_on = f"{step} a"
    result = rig.run()
    assert result.cancelled
    assert f"{step} a broke" in result.errors[0] or "boards: a" in result.errors[0]
    assert rig.events[-1] == f"{step} a"


def test_failure_of_the_last_board_wins_over_a_late_cancel(rig):
    rig.failing = {"flash b"}
    rig.cancel_on = "flash b"
    result = rig.run()
    assert (result.cancelled, result.message) == (False, "flash failed")


def test_cancel_during_the_reload_is_a_cancelled_run(rig):
    rig.reload_answer = (False, "reload cancelled")
    rig.cancel_on = "reload"
    result = rig.run()
    assert (result.success, result.cancelled) == (False, True)
    assert result.message.startswith("pipeline cancelled during reload")
    assert rig.marker() == ("mine", True)
