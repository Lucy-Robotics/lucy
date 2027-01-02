# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator.testing.user_folders import isolated_user_folders
import pytest


@pytest.fixture(autouse=True)
def user_folders(tmp_path, monkeypatch):
    with isolated_user_folders(tmp_path, monkeypatch):
        yield
