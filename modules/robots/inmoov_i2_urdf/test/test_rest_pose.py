# Copyright 2026 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from __future__ import annotations

import math
from pathlib import Path

import pytest
import yaml

DEFINITION = Path(__file__).resolve().parents[1] / "config" / "robot_definition.yaml"

REST_DEG_AND_TYPE = {
    "left_shoulder_y_torso": (0, "270"),
    "right_shoulder_y_torso": (0, "270"),
    "torso_stom_mid": (135, "270"),
    "torso_stom_top": (90, "270"),
    "head_rot": (90, "270"),
    "head_neck_roll": (90, "300"),
    "head_neck": (90, "270"),
    "head_jaw": (0, "300"),
    "head_eye_right_y": (90, "180"),
    "head_eye_right_x": (90, "180"),
    "head_eye_left_y": (90, "180"),
    "head_eye_left_x": (90, "180"),
    "head_eyelid_right_bottom": (90, "180"),
    "head_eyelid_right_top": (90, "180"),
    "head_cheek_right": (90, "180"),
    "head_cheek_left": (90, "180"),
    "head_upper_lip": (0, "180"),
    "head_eyelid_left_top": (90, "180"),
    "head_eyelid_left_bottom": (90, "180"),
    "head_eyebrow_left": (90, "180"),
    "head_eyebrow_right": (90, "180"),
    "head_forehead_right": (90, "180"),
    "head_forehead_left": (90, "180"),
}

EXPRESSION_CHANNELS = range(1, 16)


@pytest.fixture(scope="module")
def actuators():
    data = yaml.safe_load(DEFINITION.read_text(encoding="utf-8"))
    return {a["id"]: a for a in data["actuators"]}


@pytest.mark.parametrize("joint", sorted(REST_DEG_AND_TYPE))
def test_the_reviewed_rest_angle_and_servo_type_are_seeded(actuators, joint):
    degrees, servo_type = REST_DEG_AND_TYPE[joint]
    row = actuators[joint]
    assert row["servo_type"] == servo_type
    assert math.degrees(row["default"]) == pytest.approx(degrees, abs=0.01)
    assert math.degrees(row["offset"]) == pytest.approx(degrees, abs=0.01)


def test_every_expression_servo_is_a_180_degree_type(actuators):
    expression = [
        a
        for a in actuators.values()
        if a["board"] == "rp2040_torso_head" and a.get("bus") == "pca0"
    ]
    assert sorted(a["channel"] for a in expression) == list(EXPRESSION_CHANNELS)
    assert {a["servo_type"] for a in expression} == {"180"}


def test_the_head_and_torso_rows_stay_disabled_until_validated_on_the_robot(actuators):
    assert [j for j in REST_DEG_AND_TYPE if actuators[j]["enabled"]] == []


def test_the_rest_angle_is_inside_each_rows_limits(actuators):
    outside = [
        joint
        for joint in REST_DEG_AND_TYPE
        if not actuators[joint]["limit_min"]
        <= actuators[joint]["default"]
        <= actuators[joint]["limit_max"]
    ]
    assert outside == []
