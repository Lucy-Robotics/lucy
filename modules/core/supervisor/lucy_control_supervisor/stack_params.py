# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_control_supervisor.backend_files import backend_files
from lucy_control_supervisor.backend_files import config_dir_or_env
from lucy_control_supervisor.backend_files import existing_files_args
from lucy_control_supervisor.calibration_status import uncalibrated_actuators
from lucy_control_supervisor.stack_config import _StackConfig


class StackParams:

    def _declare_stack_parameters(self) -> None:
        self.declare_parameter("urdf_path", "")
        self.declare_parameter("base_path", "")
        self.declare_parameter("controllers_yaml", "")
        self.declare_parameter("use_mock_hardware", False)
        self.declare_parameter("autostart", True)
        self.declare_parameter("ros2_control_file", "inmoov_ros2_control.xacro")
        self.declare_parameter("config_dir", "")
        self.declare_parameter("package_root", "")
        self.declare_parameter("bridge_when_uncalibrated", False)
        self.declare_parameter("auto_recover", False)
        self.declare_parameter("auto_recover_max", 3)

    def _cfg(self) -> _StackConfig:
        config_dir = config_dir_or_env(self.get_parameter("config_dir").value)
        root = str(self.get_parameter("package_root").value).strip()
        package_root = Path(root).resolve() if root else None
        use_mock_hardware = bool(self.get_parameter("use_mock_hardware").value)
        if config_dir and not package_root:
            if not str(self.get_parameter("controllers_yaml").value).strip():
                raise ValueError(
                    "config_dir needs package_root to generate the ros2_control files, "
                    "or controllers_yaml to use existing ones"
                )
        files = {
            "controllers_yaml": Path(
                self.get_parameter("controllers_yaml").value
            ).resolve(),
            "ros2_control_file": str(
                self.get_parameter("ros2_control_file").value
                or "inmoov_ros2_control.xacro"
            ).strip(),
        }
        if config_dir is not None and package_root is not None:
            files = backend_files(config_dir, package_root, mock=use_mock_hardware)
        elif config_dir is not None:
            folder = files["controllers_yaml"].parent
            files["generated_xacro_args"] = existing_files_args(folder)
        return _StackConfig(
            urdf_path=Path(self.get_parameter("urdf_path").value).resolve(),
            base_path=Path(self.get_parameter("base_path").value).resolve(),
            use_mock_hardware=use_mock_hardware,
            config_dir=config_dir,
            package_root=package_root,
            bridge_when_uncalibrated=bool(
                self.get_parameter("bridge_when_uncalibrated").value
            ),
            **files,
        )

    def _load_cfg(self) -> tuple[_StackConfig, list[str]]:
        cfg = self._cfg()
        missing = (
            [] if cfg.use_mock_hardware else uncalibrated_actuators(cfg.hardware_yaml)
        )
        return cfg, missing
