# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from types import SimpleNamespace

from lucy_control_supervisor import stack_params
from lucy_control_supervisor.calibration_status import calibration_message
from lucy_control_supervisor.calibration_status import uncalibrated_actuators
from lucy_control_supervisor.stack_params import StackParams
from mixin_host import stack_config
import pytest

UNCALIBRATED = "actuators:\n  - {id: elbow}\n"


class Params(StackParams):

    def __init__(self, **values):
        self.values = {}
        self._declare_stack_parameters()
        self.values.update(values)

    def declare_parameter(self, name, default):
        self.values[name] = default

    def get_parameter(self, name):
        return SimpleNamespace(value=self.values[name])


@pytest.fixture
def hardware(tmp_path, monkeypatch):
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    config_dir = tmp_path / "hardware"
    config_dir.mkdir()
    (config_dir / "active.yaml").write_text(UNCALIBRATED, encoding="utf-8")
    return config_dir


def test_defaults_describe_a_real_robot_without_auto_recover():
    values = Params().values
    assert values["auto_recover"] is False
    assert values["auto_recover_max"] == 3
    assert values["autostart"] is True


def test_hardware_reports_the_actuators_without_limits(hardware):
    (hardware / "source.yaml").write_text(UNCALIBRATED, encoding="utf-8")
    controllers = str(hardware / "controllers.yaml")
    values = {"controllers_yaml": controllers, "urdf_path": "r.urdf"}
    cfg, missing = Params(config_dir=str(hardware), **values)._load_cfg()
    assert cfg.config_dir == hardware
    assert cfg.urdf_path.name == "r.urdf"
    assert missing == ["elbow"]


def test_mock_hardware_never_waits_for_calibration(hardware):
    values = {"controllers_yaml": "c.yaml", "use_mock_hardware": True}
    _cfg, missing = Params(config_dir=str(hardware), **values)._load_cfg()
    assert missing == []


def test_the_cache_is_refreshed_only_when_the_package_is_known(
    tmp_path, hardware, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        stack_params,
        "backend_files",
        lambda d, root, mock: calls.append((d, root, mock))
        or {"controllers_yaml": root, "ros2_control_file": "x.xacro"},
    )
    Params(config_dir=str(hardware), controllers_yaml="c.yaml")._cfg()
    Params(config_dir=str(hardware), package_root=str(tmp_path / "pkg"))._cfg()
    assert calls == [(hardware, tmp_path / "pkg", False)]


@pytest.mark.parametrize("source", ["parameter", "environment"])
def test_a_config_dir_alone_is_refused(hardware, monkeypatch, source):
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(hardware))
    config_dir = str(hardware) if source == "parameter" else ""
    with pytest.raises(ValueError, match="needs package_root.* or controllers_yaml"):
        Params(config_dir=config_dir)._load_cfg()


@pytest.mark.parametrize("mock", [True, False])
@pytest.mark.parametrize("has_limits", [True, False])
def test_existing_files_give_the_xacro_their_folder(
    tmp_path, hardware, mock, has_limits
):
    folder = tmp_path / "mine"
    folder.mkdir()
    limits = folder / "joint_limits.yaml"
    if has_limits:
        limits.touch()
    cfg = Params(
        config_dir=str(hardware),
        controllers_yaml=str(folder / "controllers.yaml"),
        use_mock_hardware=mock,
    )._cfg()
    expected = [f"ros2_control_dir:={folder.as_posix()}"]
    if has_limits:
        expected.append(f"joint_limits_file:={limits.as_posix()}")
    assert list(cfg.generated_xacro_args) == expected


def test_without_a_config_dir_the_control_file_is_the_inmoov_one(hardware):
    assert Params()._cfg().ros2_control_file == "inmoov_ros2_control.xacro"


@pytest.mark.parametrize("mock, backend", [(True, "emulator"), (False, "hardware")])
def test_existing_files_use_the_control_file_of_the_backend(hardware, mock, backend):
    values = {
        "config_dir": str(hardware),
        "controllers_yaml": "c.yaml",
        "use_mock_hardware": mock,
    }
    assert Params(**values)._cfg().ros2_control_file == f"{backend}.xacro"
    mine = Params(**values, ros2_control_file="mine.xacro")._cfg()
    assert mine.ros2_control_file == "mine.xacro"
    generated = pytest.importorskip(f"lucy_{backend}.generated")
    assert getattr(generated, f"{backend.upper()}_XACRO") == f"{backend}.xacro"


def test_a_missing_or_broken_hardware_file_counts_as_uncalibrated(tmp_path):
    assert uncalibrated_actuators(None) == []
    active = tmp_path / "active.yaml"
    assert uncalibrated_actuators(active) != []
    active.write_text("[: broken", encoding="utf-8")
    assert uncalibrated_actuators(active) != []
    active.write_text("- a list\n", encoding="utf-8")
    assert uncalibrated_actuators(active) != []


def test_existing_files_are_checked_against_their_own_source(tmp_path, hardware):
    calibrated = (
        "actuators:\n"
        "  - {id: elbow, offset: 0, limit_min: -1, limit_max: 1, default: 0}\n"
    )
    (hardware / "active.yaml").write_text(calibrated, encoding="utf-8")
    folder = tmp_path / "mine"
    folder.mkdir()
    params = Params(
        config_dir=str(hardware), controllers_yaml=str(folder / "controllers.yaml")
    )
    assert params._load_cfg()[1] != []
    (folder / "source.yaml").write_text(UNCALIBRATED, encoding="utf-8")
    cfg, missing = params._load_cfg()
    assert cfg.hardware_yaml == folder / "source.yaml"
    assert missing == ["elbow"]
    (folder / "source.yaml").write_text(calibrated, encoding="utf-8")
    assert params._load_cfg()[1] == []


def test_without_a_config_dir_there_is_no_hardware_file(hardware):
    assert Params(config_dir="")._cfg().hardware_yaml is None


def test_calibration_message_points_to_the_wizard_only_with_the_bridge(tmp_path):
    with_bridge = stack_config(tmp_path, bridge_when_uncalibrated=True)
    without = stack_config(tmp_path)
    assert calibration_message(with_bridge, ["a", "b"]).endswith(
        "(bridge started, torque off, for the calibration wizard)"
    )
    message = calibration_message(without, ["a", "b"])
    assert "no physical limits for a, b" in message
    assert message.endswith("(enter the limits in the panel's editor)")
