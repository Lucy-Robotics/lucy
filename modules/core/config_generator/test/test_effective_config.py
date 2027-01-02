# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import FrozenInstanceError

from lucy_config_generator.effective_config import content_digest
from lucy_config_generator.effective_config import EffectiveConfig
import pytest

TEXT = """\
robot: r
pins: [1, 2]
calibration: {a: 1}
definition: {hash: h}
"""


@pytest.mark.parametrize(
    "same",
    [
        "# note\n" + TEXT,
        TEXT + "meta: {name: other}\n",
        "calibration: {a: 1}\ndefinition: {hash: h}\npins:\n- 1\n- 2\nrobot: r\n",
    ],
)
def test_comments_key_order_and_root_meta_do_not_change_the_digest(same):
    assert content_digest(same) == content_digest(TEXT)


@pytest.mark.parametrize(
    "old, new",
    [
        ("[1, 2]", "[2, 1]"),
        ("[1, 2]", "['1', 2]"),
        ("a: 1", "a: 2"),
        ("a: 1", "a: 1, meta: {name: x}"),
        ("hash: h", "hash: g"),
        ("robot: r", "robot: r\n1: x"),
    ],
)
def test_any_other_difference_changes_the_digest(old, new):
    assert content_digest(TEXT.replace(old, new)) != content_digest(TEXT)


def test_a_config_is_immutable():
    config = EffectiveConfig("mine", TEXT)
    with pytest.raises(FrozenInstanceError):
        config.text = ""


def test_a_text_that_is_not_a_mapping_is_refused():
    with pytest.raises(ValueError, match="YAML root must be a mapping"):
        content_digest("- 1\n")
