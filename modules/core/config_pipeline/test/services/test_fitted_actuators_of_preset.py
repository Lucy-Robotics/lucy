# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import actuators
from lucy_config_generator.data_dir import definition_file
from lucy_config_generator.definition import generation_source
from lucy_config_generator.fitted_actuators import models_by_id
from lucy_config_pipeline.core.pipeline.config_resolution import resolve_config
from lucy_config_pipeline.core.pipeline.request import PipelineRequest
from lucy_config_pipeline.ros.config_services_node import ConfigServicesNode
from lucy_config_pipeline.ros.power_monitor import load_min_volts
from lucy_config_pipeline.ros.power_monitor import supply_present
from lucy_config_store.seeding import prepare_config_dir
from lucy_config_store.store import ConfigStore
from lucy_msgs.srv import GetConfig
import pytest
import yaml

AT_12V = "sts3215/12v_345"
AT_7V4 = "sts3215/7v4_345"
DRIVER = """
sts3215:
  protocol: feetech
  variants: {12v_345: {min_volts: 6.0}, 7v4_345: {min_volts: 4.5}}
"""
DEFINITION = f"""
actuators:
  - {{id: jaw, urdf_joint: Jaw, model: {AT_12V}}}
"""


@pytest.fixture
def robot_root(tmp_path, monkeypatch) -> Path:
    index = tmp_path / "ament" / actuators.INDEX / "lucy_feetech"
    index.parent.mkdir(parents=True)
    index.write_text(DRIVER, encoding="utf-8")
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "ament"))
    actuators.catalogue.cache_clear()
    root = tmp_path / "arm_urdf"
    definition_file(root).parent.mkdir(parents=True)
    definition_file(root).write_text(DEFINITION, encoding="utf-8")
    yield root
    actuators.catalogue.cache_clear()


@pytest.fixture
def services(rclpy_init_shutdown, robot_root, tmp_path):
    config_dir = tmp_path / "hardware"
    prepare_config_dir("arm_urdf", robot_root, str(config_dir))
    node = ConfigServicesNode(
        robot_package="arm_urdf",
        config_store=ConfigStore(config_dir),
        urdf_xacro=Path("/dev/null"),
        base_path=tmp_path,
    )
    yield node
    node.destroy_node()


def activate(node, name: str) -> None:
    store = node._store
    text = store.read_named_yaml("default")
    if name == "arm_7v4":
        text += f"fitted_actuators: {{jaw: {AT_7V4}}}\n"
    store.write_named_yaml(name, text)
    store.activate(name)


@pytest.mark.parametrize(("name", "model"), [("arm_12v", AT_12V), ("arm_7v4", AT_7V4)])
def test_the_panel_the_pipeline_and_the_launch_use_the_models_of_the_preset(
    services, robot_root, name, model
):
    activate(services, "arm_7v4")
    activate(services, name)
    store = services._store
    served = services._on_get_config(GetConfig.Request(), GetConfig.Response())
    requests = [
        PipelineRequest(mapping_file=mapping_file, dry_run=dry_run)
        for mapping_file in ("", name)
        for dry_run in (False, True)
    ]
    texts = [
        served.config_yaml,
        *(resolve_config(request, store, robot_root).text for request in requests),
        generation_source(store.config_dir, robot_root, "arm_urdf"),
    ]
    assert [models_by_id(text) for text in texts] == [{"jaw": model}] * 6
    assert yaml.safe_load(served.actuator_model_choices_yaml) == {
        "jaw": {"default": AT_12V, "options": [AT_12V, AT_7V4]}
    }


def test_a_5v3_supply_is_enough_only_for_the_7v4_preset(services):
    def powered() -> bool:
        min_volts, error = load_min_volts(services._store.read_active_yaml)
        assert not error
        return supply_present({"Jaw": 5.3}, min_volts)

    activate(services, "arm_12v")
    assert not powered()
    activate(services, "arm_7v4")
    assert powered()
