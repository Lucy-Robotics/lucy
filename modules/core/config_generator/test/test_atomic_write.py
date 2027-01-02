# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import os

from lucy_config_generator import atomic_write
import pytest


@pytest.fixture
def held_file(monkeypatch):
    """Make os.replace fail the given number of times, as while another process reads."""
    replace = os.replace
    calls = []

    def hold(platform: str, times: int):
        def refuse_then_replace(source, target):
            calls.append(target)
            if len(calls) <= times:
                raise PermissionError(5, "Access is denied")
            replace(source, target)

        monkeypatch.setattr(atomic_write.sys, "platform", platform)
        monkeypatch.setattr(atomic_write.time, "sleep", lambda _s: None)
        monkeypatch.setattr(atomic_write.os, "replace", refuse_then_replace)
        return calls

    return hold


def test_windows_waits_for_a_file_another_process_holds(tmp_path, held_file):
    held_file("win32", times=3)
    atomic_write.atomic_write_text(tmp_path / "default.yaml", "robot: a")
    assert (tmp_path / "default.yaml").read_text() == "robot: a"


def test_windows_gives_up_on_a_file_it_may_never_write(tmp_path, held_file):
    held_file("win32", times=1000)
    with pytest.raises(PermissionError):
        atomic_write.atomic_write_text(tmp_path / "default.yaml", "robot: a")
    assert list(tmp_path.iterdir()) == []


def test_elsewhere_a_refused_write_fails_at_once(tmp_path, held_file):
    calls = held_file("linux", times=1000)
    with pytest.raises(PermissionError):
        atomic_write.atomic_write_text(tmp_path / "default.yaml", "robot: a")
    assert len(calls) == 1
