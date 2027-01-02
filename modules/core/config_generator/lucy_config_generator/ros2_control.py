# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CommandInterface:

    name: str
    minimum: float | None = None
    maximum: float | None = None


@dataclass(frozen=True)
class Joint:

    name: str
    params: tuple[tuple[str, Any], ...]
    command_interfaces: tuple[CommandInterface, ...]
    state_interfaces: tuple[str, ...]


@dataclass(frozen=True)
class ControlSystem:

    name: str
    joints: tuple[Joint, ...]


@dataclass(frozen=True)
class Controller:

    name: str
    controller_type: str
    parameters: tuple[tuple[str, Any], ...]
