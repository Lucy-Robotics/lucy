# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_config_pipeline.core.pipeline import backend_stack
from lucy_config_pipeline.core.pipeline import execute
from lucy_config_pipeline.core.pipeline import render_phase
from lucy_config_store.store import ConfigStore
import pytest

FULL_RUN = [
    "hardware files",
    "tables",
    "build a",
    "build b",
    "flash a",
    "flash b",
    "reload",
]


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
        ({"dry_run": True}, None, ["hardware files"], "pipeline completed"),
        (
            {"dry_run": True, "simulation_only": True, "build_only": True},
            None,
            ["hardware files"],
            "pipeline completed",
        ),
        (
            {"build_only": True},
            None,
            ["hardware files", "tables", "build a", "build b"],
            "pipeline completed",
        ),
        (
            {"simulation_only": True},
            None,
            ["hardware files", "reload"],
            "pipeline completed",
        ),
        (
            {"build_only": True},
            {"a": "", "b": ""},
            ["hardware files"],
            "pipeline completed, build skipped for a, b: "
            "all selected boards have empty serial_id",
        ),
        (
            {},
            {"a": "", "b": ""},
            ["hardware files", "reload"],
            "pipeline completed, build and flash skipped for a, b: "
            "all selected boards have empty serial_id",
        ),
        (
            {},
            {"linux_arm": ""},
            ["hardware files", "reload"],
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


@pytest.fixture
def without_hardware(rig, monkeypatch):
    rig.active_backend = "emulator"
    render = {
        "emulator": render_phase.run_backend_stack,
        "hardware": backend_stack.run_backend_stack,
    }
    monkeypatch.setattr(backend_stack, "is_installed", lambda name: name != "hardware")
    monkeypatch.setattr(
        render_phase,
        "run_backend_stack",
        lambda backend, *args, **options: render[backend](backend, *args, **options),
    )
    return rig


@pytest.mark.parametrize(
    "flags, serials, events",
    [
        ({"boards_to_flash": ()}, {"a": "", "b": ""}, ["emulator files", "reload"]),
        (
            {"boards_to_flash": ("b",)},
            {"a": "A", "b": ""},
            ["emulator files", "reload"],
        ),
        ({"dry_run": True}, {"a": "A", "b": "B"}, ["emulator files"]),
        ({"dry_run": True}, {"a": "", "b": ""}, ["emulator files"]),
    ],
)
def test_a_run_without_firmware_does_not_need_the_hardware_module(
    without_hardware, flags, serials, events
):
    without_hardware.serials = serials
    result = without_hardware.run(**flags)
    assert result.success, result.message
    assert without_hardware.events == events


@pytest.mark.parametrize("flags", [{}, {"build_only": True}])
def test_a_firmware_run_without_the_hardware_module_is_refused_before_the_build(
    without_hardware, flags
):
    without_hardware.serials["b"] = ""
    result = without_hardware.run(**flags)
    assert not result.success
    assert "lucy_hardware is not installed" in result.message
    assert without_hardware.events == ["emulator files"]


def test_an_absent_active_backend_is_refused_even_without_firmware(without_hardware):
    without_hardware.active_backend = "hardware"
    result = without_hardware.run(dry_run=True)
    assert not result.success
    assert "lucy_hardware is not installed" in result.message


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
    assert rig.events == [
        "hardware files",
        "tables",
        "build a",
        "flash a",
        "reload",
    ]


def test_build_only_builds_the_boards_without_a_serial_too(rig):
    rig.serials["b"] = ""
    assert rig.run(build_only=True).success
    assert rig.events == ["hardware files", "tables", "build a", "build b"]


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
    assert rig.events == ["hardware files", "tables", "build a", "flash a", "reload"]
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

    monkeypatch.setattr(ConfigStore, "clear_flashed_preset_unlocked", refuse)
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
