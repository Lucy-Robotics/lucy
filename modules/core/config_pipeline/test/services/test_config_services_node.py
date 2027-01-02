from pathlib import Path

from lucy_config_pipeline.core.validation import ValidationReport
from lucy_config_pipeline.ros import config_services_node
from lucy_config_pipeline.ros.config_services_node import ConfigServicesNode
from lucy_config_store.config_lock import CONFIG_BUSY
from lucy_config_store.config_lock import configuration_lock
from lucy_config_store.store import ConfigStore
import pytest
import rclpy


@pytest.fixture
def rclpy_init_shutdown():
    rclpy.init()
    yield
    rclpy.shutdown()


class TestConfigServicesNode:
    def test_get_config_missing_returns_failure(
        self, rclpy_init_shutdown, tmp_path: Path
    ):
        """Unknown/active config on an empty store fails gracefully."""
        from lucy_msgs.srv import GetConfig

        node = ConfigServicesNode(
            robot_package="test_pkg",
            config_store=ConfigStore(tmp_path / "hardware"),
            urdf_xacro=Path("/dev/null"),
            base_path=tmp_path,
        )
        try:
            response = node._on_get_config(GetConfig.Request(), GetConfig.Response())
            assert response.success is False
            assert response.robot_package == "test_pkg"
        finally:
            node.destroy_node()

    def test_get_config_serves_the_specs_of_the_actuators_it_uses(
        self, rclpy_init_shutdown, feetech_installed, tmp_path: Path
    ):
        from lucy_msgs.srv import GetConfig
        import yaml

        store = ConfigStore(tmp_path / "hardware")
        store.ensure_layout()
        store.write_named_yaml(
            "arm",
            "actuators:\n"
            "  - {id: a, urdf_joint: A, model: sts3215/12v_345}\n"
            "  - {id: b, urdf_joint: B}\n",
        )
        node = ConfigServicesNode(
            robot_package="test_pkg",
            config_store=store,
            urdf_xacro=Path("/dev/null"),
            base_path=tmp_path,
        )
        try:
            response = node._on_get_config(
                GetConfig.Request(config_name="arm"), GetConfig.Response()
            )
            actuator_models = yaml.safe_load(response.actuator_models_yaml)
            assert response.success is True
            assert list(actuator_models) == ["sts3215/12v_345"]
            assert actuator_models["sts3215/12v_345"]["min_volts"] == 6.0
        finally:
            node.destroy_node()

    def test_changes_say_why_they_are_refused_during_a_run(
        self, rclpy_init_shutdown, monkeypatch, tmp_path: Path
    ):
        from lucy_msgs.srv import ActivateConfig, DeleteConfig, SaveConfig

        monkeypatch.setattr(config_services_node, "validate_schema", lambda _text: {})
        monkeypatch.setattr(
            config_services_node, "urdf_crosscheck", lambda *a: ValidationReport([], [])
        )
        store = ConfigStore(tmp_path / "hardware")
        store.write_named_yaml("arm", "version: 1\n")
        node = ConfigServicesNode(
            robot_package="test_pkg",
            config_store=store,
            urdf_xacro=Path("/dev/null"),
            base_path=tmp_path,
        )
        new = {"config_name": "new", "config_yaml": "version: 1\n"}
        calls = [
            (node._on_activate_config, ActivateConfig, {"config_name": "arm"}),
            (node._on_delete_config, DeleteConfig, {"config_name": "arm"}),
            (node._on_save_config, SaveConfig, {**new, "activate": True}),
        ]
        try:
            with configuration_lock(store.config_dir):
                for handler, service, fields in calls:
                    answer = handler(service.Request(**fields), service.Response())
                    assert (answer.success, answer.message) == (False, CONFIG_BUSY)
                assert store.list_configs() == ["arm"]
                saved = node._on_save_config(
                    SaveConfig.Request(**new), SaveConfig.Response()
                )
                assert saved.success
            handler, service, fields = calls[-1]
            assert handler(service.Request(**fields), service.Response()).success
            assert store.get_active_name() == "new"
        finally:
            node.destroy_node()
