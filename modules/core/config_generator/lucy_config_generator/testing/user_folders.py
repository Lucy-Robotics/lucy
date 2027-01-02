# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pytest

from ..actuators import catalogue


@contextmanager
def isolated_user_folders(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    monkeypatch.setenv("LUCY_DATA_DIR", str(folder / "data"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(folder / "cache"))
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(folder / "no_overlay"))
    catalogue.cache_clear()
    try:
        yield
    finally:
        catalogue.cache_clear()


def folder_tokens(folder: Path, run_dir: Path, repository: Path) -> dict[Path, str]:
    return {
        run_dir: "<run>",
        folder / "cache": "<cache>",
        folder / "data": "<data>",
        repository: "<repo>",
    }
