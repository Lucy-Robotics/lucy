# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator import actuators
from lucy_gazebo import stack
import pytest


@pytest.fixture(autouse=True)
def user_folders(tmp_path, monkeypatch):
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    monkeypatch.setenv("LUCY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "no_overlay"))
    monkeypatch.setattr(stack, "ensure_sim_meshes", lambda *_args: None)
    actuators.catalogue.cache_clear()
    yield
    actuators.catalogue.cache_clear()
