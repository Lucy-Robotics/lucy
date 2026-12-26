# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import os
import subprocess

from lucy_config_generator.actuators import require_actuator_drivers
from lucy_config_generator.data_dir import CONFIG_DIR_ENV
from lucy_control_supervisor import bridge_process
from lucy_control_supervisor.bridges import bridge_executable
from lucy_control_supervisor.bridges import BRIDGE_EXECUTABLES
from lucy_control_supervisor.bridges import bridge_processes
from lucy_control_supervisor.bridges import SIMULATED_BRIDGES
from lucy_control_supervisor.stack_config import _StackConfig


# Set by lucyd (hardware.control@): the bridges are units of the robot module, not
# children of this supervisor.
BRIDGES_EXTERNAL_ENV = "LUCY_BRIDGES_EXTERNAL"


class BridgeLauncher:

    def start_bridges(self, cfg: _StackConfig, urdf_xml: str) -> None:
        log = self._logger
        if os.environ.get(BRIDGES_EXTERNAL_ENV):
            log.info(
                f"{BRIDGES_EXTERNAL_ENV} is set: the bridges run as their own units"
            )
            return
        bridge = os.environ.get("LUCY_BRIDGE", "").strip()
        if not bridge:
            log.warning(
                "real hardware without a bridge: LUCY_BRIDGE is unset, so no host firmware "
                "drives the robot. Set bridge: <"
                + "|".join(BRIDGE_EXECUTABLES)
                + "> in the robot package's config/control.launch.yaml"
            )
            return
        if cfg.config_dir is None:
            log.error(
                f"LUCY_BRIDGE: no hardware config directory: set {CONFIG_DIR_ENV} or the "
                "config_dir parameter (lucy.launch.py sets it)"
            )
            return
        try:
            processes = bridge_processes(bridge, cfg.hardware_yaml, urdf_xml)
        except ValueError as exc:
            log.error(f"LUCY_BRIDGE: {exc}")
            return
        if not processes:
            log.warning(
                f"{bridge}: nothing to drive in this robot"
                + (
                    " (no board in hardware/active.yaml; with several boards, each "
                    "needs a serial_id)"
                    if bridge == "mcu_bridge"
                    else ""
                )
            )
            return
        try:
            require_actuator_drivers(cfg.hardware_yaml)
        except LookupError as exc:
            if bridge not in SIMULATED_BRIDGES:
                log.error(str(exc))
                return
            log.warning(f"{exc}. Simulating these servos from the URDF limits only")
        try:
            executable = bridge_executable(bridge)
        except LookupError as exc:
            log.error(str(exc))
            return
        for node_name, args in processes:
            log.info(f"starting {bridge} {' '.join(args)}")
            popen = self._popen(
                [executable, *args],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=os.environ.copy(),
                **bridge_process.popen_kwargs(),
            )
            self.track(f"{bridge}_{node_name}", popen, "bridge")
