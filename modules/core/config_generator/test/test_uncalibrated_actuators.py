# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator.uncalibrated import uncalibrated_actuators
from lucy_config_generator.uncalibrated import UNREADABLE_CONFIG
import pytest


@pytest.mark.parametrize(
    "content", [None, b"- just\n- a list\n", b"[: broken", b"\xff"]
)
def test_an_unreadable_config_is_uncalibrated(tmp_path, content):
    config = tmp_path / "source.yaml"
    if content is not None:
        config.write_bytes(content)
    assert uncalibrated_actuators(config) == [UNREADABLE_CONFIG]


def test_a_config_without_actuators_is_calibrated(tmp_path):
    config = tmp_path / "source.yaml"
    config.write_text("actuators: []\n", encoding="utf-8")
    assert uncalibrated_actuators(config) == []
