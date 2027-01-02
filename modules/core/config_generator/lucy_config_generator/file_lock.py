# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
from typing import IO
from typing import Iterator

FIRMWARE_LOCK_FILE = ".firmware.lock"
FIRMWARE_BUSY = (
    "the firmware sources are in use by another build or flash: "
    "try again when it is done"
)


class LockBusy(RuntimeError):
    pass


def _lock(handle: IO[str]) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                return
            except OSError:
                continue
    import fcntl

    fcntl.flock(handle, fcntl.LOCK_EX)


def _try_lock(handle: IO[str]) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        return False
    return True


def _unlock(handle: IO[str]) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(handle, fcntl.LOCK_UN)


@contextmanager
def locked_dir(directory: Path) -> Iterator[None]:
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / ".lock", "w", encoding="utf-8") as handle:
        _lock(handle)
        try:
            yield
        finally:
            _unlock(handle)


@contextmanager
def try_locked(path: Path, busy_message: str) -> Iterator[None]:
    with open(path, "w", encoding="utf-8") as handle:
        if not _try_lock(handle):
            raise LockBusy(busy_message)
        try:
            yield
        finally:
            _unlock(handle)


@contextmanager
def firmware_lock(source_dir: Path) -> Iterator[None]:
    source_dir = source_dir.resolve(strict=True)
    with try_locked(source_dir / FIRMWARE_LOCK_FILE, FIRMWARE_BUSY):
        yield
