# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Any

import yaml

from .definition import META_KEY


def _canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return ("map", sorted((repr(k), _canonical(v)) for k, v in value.items()))
    if isinstance(value, list):
        return [_canonical(item) for item in value]
    return repr(value)


def content_digest(text: str) -> str:
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("YAML root must be a mapping")
    data.pop(META_KEY, None)
    return hashlib.sha256(repr(_canonical(data)).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class EffectiveConfig:
    name: str
    text: str
