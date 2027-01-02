# GENERATED from hardware/common/shm_layout.toml, DO NOT EDIT. Run:
# python modules/backends/hardware/scripts/generate_shm_layout.py
# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

LAYOUT_VERSION = 0xa22a5699
HEADER = {
    "command_seq": ("uint64", 0),
    "layout_version": ("uint32", 8),
    "state_seq": ("uint64", 64),
    "heartbeat": ("uint64", 128),
    "max_actuators": ("uint32", 136),
    "link_state": ("uint32", 140),
}
PAYLOAD_OFFSET = 144
ELEMENT = "float32"
COLUMNS = (
    "commands",
    "velocities",
    "accelerations",
    "torque_enabled",
    "positions",
    "temperatures",
    "efforts",
    "currents",
    "loads",
    "voltages",
)
