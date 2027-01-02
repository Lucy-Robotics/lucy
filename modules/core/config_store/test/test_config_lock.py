# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from contextlib import ExitStack
import os

from lucy_config_generator.file_lock import LockBusy
from lucy_config_store import seeding
from lucy_config_store.config_lock import configuration_lock
from lucy_config_store.seeding import seed_config_dir
from lucy_config_store.store import ConfigStore
import pytest


@pytest.fixture
def definition(tmp_path):
    path = tmp_path / "robot_definition.yaml"
    path.write_text("robot: r\n", encoding="utf-8")
    return path


@pytest.fixture
def config_dir(tmp_path):
    return tmp_path / "hardware"


def test_saving_and_activating_is_refused_before_the_preset_is_written(config_dir):
    store = ConfigStore(config_dir)
    store.write_named_yaml("a", "version: 1\n")
    with configuration_lock(config_dir):
        with pytest.raises(LockBusy, match="try again"):
            store.save_and_activate("a", "version: 2\n")
    assert store.read_named_yaml("a") == "version: 1\n"
    store.save_and_activate("a", "version: 2\n")
    assert store.get_active_name() == "a"
    assert "version: 2" in store.read_active_yaml()


def test_another_name_of_the_default_preset_file_is_locked_too(config_dir):
    store = ConfigStore(config_dir)
    store.write_named_yaml("default", "version: 1\n")
    os.link(store.named_dir / "default.yaml", store.named_dir / "alias.yaml")
    with configuration_lock(config_dir):
        with pytest.raises(LockBusy):
            store.write_named_yaml("alias", "version: 2\n")
    assert store.read_named_yaml("default") == "version: 1\n"


def test_an_up_to_date_directory_is_opened_under_a_held_lock(config_dir, definition):
    assert seed_config_dir(config_dir, definition, "r")
    with configuration_lock(config_dir):
        assert not seed_config_dir(config_dir, definition, "r")


def test_restoring_only_the_default_preset_waits_for_the_next_start(
    config_dir, definition
):
    seed_config_dir(config_dir, definition, "r")
    default = config_dir / "configs" / "default.yaml"
    default.write_text("edited: true\n", encoding="utf-8")
    with configuration_lock(config_dir):
        assert not seed_config_dir(config_dir, definition, "r")
        assert default.read_text(encoding="utf-8") == "edited: true\n"
    seed_config_dir(config_dir, definition, "r")
    assert default.read_text(encoding="utf-8").startswith("robot: r")


def test_a_needed_seeding_is_refused_when_the_lock_stays_held(
    config_dir, definition, monkeypatch
):
    monkeypatch.setattr(seeding, "SEED_WAIT_SECONDS", 0)
    with configuration_lock(config_dir):
        with pytest.raises(LockBusy):
            seed_config_dir(config_dir, definition, "r")
    assert not (config_dir / "active.yaml").exists()


@pytest.mark.parametrize("seeded_meanwhile", [False, True])
def test_two_first_starts_seed_once(
    config_dir, definition, monkeypatch, seeded_meanwhile
):
    first = ExitStack()
    first.enter_context(configuration_lock(config_dir))

    def first_finishes(_seconds):
        first.close()
        if seeded_meanwhile:
            seed_config_dir(config_dir, definition, "r")

    monkeypatch.setattr(seeding.time, "sleep", first_finishes)
    assert seed_config_dir(config_dir, definition, "r") is not seeded_meanwhile
    assert (config_dir / "active.yaml").is_file()
    assert not (config_dir / "backups").exists()
