# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator import actuators
import pytest


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for name in (
        "LUCY_DATA_DIR",
        "LUCY_CACHE_DIR",
        "LUCY_CONFIG_DIR",
        "LUCY_SIM_MESHES_DIR",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))


@pytest.fixture
def install_actuators(monkeypatch, tmp_path):
    """Install drivers holding the given actuators, and no other."""
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path))

    def install(package, text):
        path = tmp_path / actuators.INDEX / package
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        actuators.catalogue.cache_clear()

    yield install
    actuators.catalogue.cache_clear()
