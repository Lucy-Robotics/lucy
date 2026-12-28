# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from concurrent.futures.process import BrokenProcessPool
from contextlib import contextmanager

from lucy_config_generator.file_lock import FIRMWARE_BUSY
from lucy_config_generator.file_lock import firmware_lock
from lucy_config_pipeline.core.pipeline import execute
from lucy_config_pipeline.core.pipeline import flash
from lucy_config_store.config_lock import CONFIG_BUSY
from pipeline_rig import change
from pipeline_rig import die_during
from pipeline_rig import prepare
from pipeline_rig import run_pipeline_at
import pytest

TEXT = "version: 2\n"
DEFINITION = "robot: r\nactuators: []\n"
CHANGED = "the active configuration changed during the run"
REFUSED = [
    ("activate", "other"),
    ("delete", "other"),
    ("write_named_yaml", "default", TEXT),
    ("save_and_activate", "new", TEXT),
    ("clear_flashed_preset",),
    ("record_flashed_preset", "other"),
]


@pytest.fixture
def store(rig):
    store = rig.store()
    store.write_named_yaml("other", TEXT)
    return store


@pytest.mark.parametrize("event", ["cache", "build a", "flash b", "reload"])
def test_other_processes_cannot_change_the_configuration_during_a_run(
    rig, store, elsewhere, event
):
    active = store.active_yaml

    def try_everything():
        before = active.read_bytes()
        answers = {elsewhere(change, store.config_dir, *call) for call in REFUSED}
        return answers, active.read_bytes() == before

    rig.during[event] = try_everything
    assert rig.run().success
    assert rig.seen == [({CONFIG_BUSY}, True)]
    assert store.list_configs() == ["mine", "other"]
    assert elsewhere(change, store.config_dir, "activate", "other") == "done"
    assert store.get_active_name() == "other"


def test_the_store_that_started_the_run_is_refused_too(rig, store):
    rig.during["flash a"] = lambda: change(store.config_dir, "activate", "other")
    assert rig.run().success
    assert rig.seen == [CONFIG_BUSY]


def test_a_named_preset_is_saved_during_a_run(rig, store, elsewhere):
    rig.during["flash a"] = lambda: elsewhere(
        change, store.config_dir, "write_named_yaml", "arm", TEXT
    )
    assert rig.run().success
    assert rig.seen == ["done"]
    assert store.read_named_yaml("arm") == TEXT


@pytest.mark.parametrize("failing", ["build a", "flash a", "reload"])
def test_a_failed_run_releases_both_locks(rig, store, elsewhere, tmp_path, failing):
    rig.failing = {failing}
    assert not rig.run().success
    assert elsewhere(change, store.config_dir, "activate", "other") == "done"
    message = elsewhere(run_pipeline_at, tmp_path, "second", "fw", {})
    assert message == "pipeline completed"


def test_a_killed_run_leaves_no_lock_behind(rig, store, elsewhere, tmp_path):
    with pytest.raises(BrokenProcessPool):
        elsewhere(die_during, tmp_path, "flash a")
    assert rig.run().success
    assert change(store.config_dir, "activate", "other") == "done"


@pytest.mark.parametrize(
    "flags, message",
    [
        ({}, CONFIG_BUSY),
        ({"simulation_only": True}, CONFIG_BUSY),
        ({"dry_run": True}, "pipeline completed"),
    ],
)
def test_only_runs_that_apply_need_the_configuration(
    rig, elsewhere, tmp_path, flags, message
):
    rig.during["flash a"] = lambda: elsewhere(
        run_pipeline_at, tmp_path, "hardware", "fw", flags
    )
    assert rig.run().success
    assert rig.seen == [message]


@pytest.mark.parametrize("event", ["tables", "build a", "flash b"])
@pytest.mark.parametrize("flags", [{}, {"build_only": True}])
def test_two_configurations_sharing_the_firmware_sources_conflict(
    rig, elsewhere, tmp_path, event, flags
):
    rig.during[event] = lambda: elsewhere(
        run_pipeline_at, tmp_path, "second", "fw", flags
    )
    assert rig.run().success
    assert rig.seen == [FIRMWARE_BUSY]


@pytest.mark.parametrize(
    "event, source, flags",
    [
        ("flash a", "fw2", {}),
        ("flash a", "fw", {"simulation_only": True}),
        ("flash a", "fw", {"dry_run": True}),
        ("reload", "fw", {}),
    ],
)
def test_runs_that_share_nothing_in_use_are_independent(
    rig, elsewhere, tmp_path, event, source, flags
):
    rig.during[event] = lambda: elsewhere(
        run_pipeline_at, tmp_path, "second", source, flags
    )
    assert rig.run().success
    assert rig.seen == ["pipeline completed"]


def test_the_firmware_stays_locked_while_a_mega_is_kept_off_its_port(
    rig, elsewhere, tmp_path, monkeypatch
):
    data = rig.data()
    data["boards"]["a"]["board_class"] = "i2c_pwm_only"
    monkeypatch.setattr(execute, "validate_schema", lambda _text: data)
    monkeypatch.setattr(execute, "run_build_phase", lambda **_kwargs: [])
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    elf = rig.paths.firmware_dir / "arduino_mega" / "a.elf"
    elf.parent.mkdir(parents=True)
    elf.touch()
    (rig.build_dir / "b.uf2").touch()
    monkeypatch.setattr(flash, "mega_port", lambda _serial: "port")
    in_use = []

    @contextmanager
    def port_marker(_serial):
        in_use.append("a")
        yield
        assert elsewhere(run_pipeline_at, tmp_path, "second", "fw", {}) == FIRMWARE_BUSY
        in_use.clear()

    monkeypatch.setattr(flash, "mega_flash_lock", port_marker)
    rig.during["reload"] = lambda: (
        list(in_use),
        elsewhere(run_pipeline_at, tmp_path, "second", "fw", {}),
    )
    result = rig.run()
    assert result.success, result.errors
    assert rig.seen == [(["a"], FIRMWARE_BUSY)]
    assert in_use == []
    message = elsewhere(run_pipeline_at, tmp_path, "second", "fw", {})
    assert message == "pipeline completed"


def test_build_only_holds_the_firmware_but_not_the_configuration(
    rig, store, elsewhere, tmp_path
):
    rig.during["build a"] = lambda: (
        elsewhere(change, store.config_dir, "activate", "other"),
        elsewhere(run_pipeline_at, tmp_path, "second", "fw", {}),
    )
    assert rig.run(build_only=True).success
    assert rig.seen == [("done", FIRMWARE_BUSY)]


def test_boards_without_a_serial_ignore_a_busy_firmware(rig, tmp_path):
    rig.serials = {"a": ""}
    with firmware_lock(tmp_path / "src" / "fw"):
        assert rig.run().success


@pytest.mark.parametrize(
    "event, flags, flashed",
    [
        ("build b", {}, []),
        ("flash b", {}, ["a", "b"]),
        ("flash a", {"boards_to_flash": ("a",)}, ["a"]),
        ("cache", {"simulation_only": True}, []),
    ],
)
@pytest.mark.parametrize(
    "edit",
    [
        lambda text: text.replace("version: 1", "version: 9"),
        lambda text: text.replace("name: mine", "name: other"),
        lambda text: "{broken",
    ],
    ids=["content", "name", "broken"],
)
def test_a_write_that_ignores_the_lock_stops_the_run(rig, event, flags, flashed, edit):
    active = rig.store().active_yaml

    def write() -> None:
        before = active.read_text()
        active.write_text(edit(before))
        assert active.read_text() != before

    rig.during[event] = write
    result = rig.run(**flags)
    assert not result.success
    assert CHANGED in result.message and "not confirmed" in result.message
    assert CHANGED in result.errors[0]
    assert result.boards_flashed == flashed
    assert rig.events[-1] == event
    assert rig.store().get_flashed_name() in ("", "old")
    assert all(board in result.message for board in flashed)


@pytest.mark.parametrize("default_lost", [False, True])
def test_a_reload_can_prepare_the_configuration_from_another_process(
    rig, elsewhere, tmp_path, default_lost
):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "robot_definition.yaml").write_text(DEFINITION)
    config_dir = rig.paths.config_dir
    default = config_dir / "configs" / "default.yaml"
    prepare(config_dir, tmp_path)

    def restart():
        if default_lost:
            default.unlink()
        return elsewhere(prepare, config_dir, tmp_path)

    rig.during["reload"] = restart
    result = rig.run()
    assert (result.success, rig.seen) == (True, ["hardware"]), result.errors
    prepare(config_dir, tmp_path)
    assert default.is_file()
