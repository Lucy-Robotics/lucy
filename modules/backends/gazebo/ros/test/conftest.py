# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator.testing.user_folders import isolated_user_folders
from lucy_gazebo import stack
import pytest


@pytest.fixture(autouse=True)
def user_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "ensure_sim_meshes", lambda *_args: None)
    with isolated_user_folders(tmp_path, monkeypatch):
        yield
