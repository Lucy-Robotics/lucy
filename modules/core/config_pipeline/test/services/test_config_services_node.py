from pathlib import Path

from lucy_config_pipeline.core.validation import ValidationReport
from lucy_config_pipeline.ros.config_services_node import ConfigServicesNode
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

    @pytest.mark.parametrize("activate", [True, False])
    def test_save_with_activate_writes_nothing_while_a_preset_is_applied(
        self, rclpy_init_shutdown, monkeypatch, tmp_path: Path, activate: bool
    ):
        from lucy_config_pipeline.ros import config_services_node
        from lucy_msgs.srv import SaveConfig

        monkeypatch.setattr(config_services_node, "validate_schema", lambda _text: {})
        monkeypatch.setattr(
            config_services_node,
            "urdf_crosscheck",
            lambda *_args: ValidationReport([], []),
        )
        store = ConfigStore(tmp_path / "hardware")
        node = ConfigServicesNode(
            robot_package="test_pkg",
            config_store=store,
            urdf_xacro=Path("/dev/null"),
            base_path=tmp_path,
        )
        request = SaveConfig.Request(
            config_name="arm", config_yaml="version: 1\n", activate=activate
        )
        try:
            with store.apply_lock:
                response = node._on_save_config(request, SaveConfig.Response())
            assert response.success is not activate
            assert ("being applied" in response.message) is activate
            assert store.list_configs() == ([] if activate else ["arm"])
        finally:
            node.destroy_node()
