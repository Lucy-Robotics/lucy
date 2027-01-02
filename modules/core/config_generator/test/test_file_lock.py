# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import subprocess
import sys
import threading
from types import SimpleNamespace

from lucy_config_generator import file_lock
from lucy_config_generator.file_lock import firmware_lock
from lucy_config_generator.file_lock import LockBusy
from lucy_config_generator.file_lock import locked_dir
from lucy_config_generator.file_lock import try_locked
import pytest


@pytest.mark.skipif(sys.platform == "win32", reason="flock path")
def test_second_holder_waits_until_the_first_releases(tmp_path):
    order = []
    first_in = threading.Event()
    release = threading.Event()

    def first():
        with locked_dir(tmp_path):
            order.append("first in")
            first_in.set()
            release.wait(5)
            order.append("first out")

    def second():
        first_in.wait(5)
        with locked_dir(tmp_path):
            order.append("second in")

    a = threading.Thread(target=first)
    b = threading.Thread(target=second)
    a.start()
    b.start()
    b.join(0.3)
    assert order == ["first in"]
    release.set()
    a.join(5)
    b.join(5)
    assert order == ["first in", "first out", "second in"]


def test_locked_dir_creates_the_missing_directory(tmp_path):
    target = tmp_path / "a" / "b"
    with locked_dir(target):
        assert (target / ".lock").is_file()


class FakeMsvcrt:
    LK_LOCK = 1
    LK_UNLCK = 0
    LK_NBLCK = 2

    def __init__(self, failures):
        self.failures = failures
        self.calls = []

    def locking(self, fd, mode, size):
        self.calls.append((mode, size))
        if mode == self.LK_LOCK and self.failures:
            self.failures -= 1
            raise OSError("busy")
        if mode == self.LK_NBLCK and self.failures:
            raise PermissionError("busy")


def test_windows_lock_retries_until_granted_then_unlocks(tmp_path, monkeypatch):
    fake = FakeMsvcrt(failures=2)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.setattr(file_lock, "os", SimpleNamespace(name="nt"))
    with locked_dir(tmp_path):
        assert fake.calls == [(1, 1), (1, 1), (1, 1)]
    assert fake.calls[-1] == (0, 1)


def test_windows_busy_lock_is_refused_at_once(tmp_path, monkeypatch):
    fake = FakeMsvcrt(failures=1)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    monkeypatch.setattr(file_lock, "os", SimpleNamespace(name="nt"))
    with pytest.raises(LockBusy, match="in use"):
        with try_locked(tmp_path / "lock", "in use"):
            pass
    assert fake.calls == [(2, 1)]
    fake.failures = 0
    with try_locked(tmp_path / "lock", "in use"):
        pass
    assert fake.calls[1:] == [(2, 1), (0, 1)]


@pytest.mark.parametrize("error", [None, ValueError])
def test_a_busy_lock_is_refused_until_its_holder_leaves(tmp_path, error):
    lock = tmp_path / "lock"
    try:
        with try_locked(lock, "in use"):
            with pytest.raises(LockBusy, match="in use"):
                with try_locked(lock, "in use"):
                    pass
            if error:
                raise error
    except ValueError:
        pass
    with try_locked(lock, "in use"):
        pass


HOLDER = """
import subprocess, sys
from pathlib import Path
from lucy_config_generator.file_lock import try_locked
with try_locked(Path(sys.argv[1]), "in use"):
    wait = [sys.executable, "-c", "import sys; sys.stdin.read()"]
    subprocess.Popen(wait, stdin=sys.stdin, stdout=sys.stdout)
    print("held", flush=True)
    sys.stdin.read()
"""


def test_a_killed_holder_frees_the_lock_even_if_its_child_lives_on(tmp_path):
    lock = tmp_path / "lock"
    pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE}
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(lock)], **pipes)
    try:
        assert holder.stdout.readline().strip() == b"held"
        with pytest.raises(LockBusy):
            with try_locked(lock, "in use"):
                pass
        holder.kill()
        holder.wait(30)
        with try_locked(lock, "in use"):
            pass
    finally:
        holder.kill()
        holder.communicate(timeout=30)


def test_the_firmware_lock_never_creates_the_sources(tmp_path):
    with pytest.raises(FileNotFoundError):
        with firmware_lock(tmp_path / "missing"):
            pass
    assert not (tmp_path / "missing").exists()


def test_the_firmware_lock_is_one_per_resolved_directory(tmp_path):
    (tmp_path / "fw" / "sub").mkdir(parents=True)
    with firmware_lock(tmp_path / "fw"):
        with pytest.raises(LockBusy, match="firmware sources are in use"):
            with firmware_lock(tmp_path / "fw" / "sub" / ".."):
                pass
