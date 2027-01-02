# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import multiprocessing

from pipeline_rig import install_fakes
from pipeline_rig import Rig
import pytest


@pytest.fixture
def rig(tmp_path, monkeypatch) -> Rig:
    rig = Rig(tmp_path)
    install_fakes(rig, monkeypatch)
    return rig


@pytest.fixture
def elsewhere():
    spawn = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=1, mp_context=spawn) as other_process:

        def call(function, *args):
            return other_process.submit(function, *args).result(timeout=60)

        yield call
