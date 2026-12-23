"""Fixtures shared by the client registry and control lock test suites."""

from __future__ import annotations

from lucy_config_generator import actuators
from lucy_config_pipeline.ros.client_registry_node import ClientRegistryNode
import pytest
import rclpy


@pytest.fixture
def rclpy_init_shutdown():
    rclpy.init()
    yield
    rclpy.shutdown()


@pytest.fixture
def node(rclpy_init_shutdown):
    n = ClientRegistryNode()
    yield n
    n.destroy_node()


@pytest.fixture
def feetech_installed(monkeypatch, tmp_path):
    path = tmp_path / "ament" / actuators.INDEX / "lucy_feetech"
    path.parent.mkdir(parents=True)
    path.write_text(
        "sts3215: {variants: {12v_345: {min_volts: 6.0}, 7v4_345: {min_volts: 4.5}}}",
        encoding="utf-8",
    )
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "ament"))
    actuators.catalogue.cache_clear()
    yield
    actuators.catalogue.cache_clear()
