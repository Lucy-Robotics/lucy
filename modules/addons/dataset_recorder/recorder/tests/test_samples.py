# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from dataset_recorder.errors import RecorderError
from dataset_recorder.samples import KEPT_S
from dataset_recorder.samples import Samples
import pytest


@pytest.fixture
def samples():
    samples = Samples("the source")
    for arrived in (1.0, 2.0, 3.0):
        samples.add(f"sent at {arrived}", arrived)
    return samples


def test_a_moment_gets_the_newest_value_that_had_arrived(samples):
    assert samples.at(2.0) == "sent at 2.0"
    assert samples.at(2.9) == "sent at 2.0"


def test_a_value_that_arrived_later_is_never_used(samples):
    with pytest.raises(RecorderError, match="the source stopped arriving"):
        samples.at(0.9)


def test_a_value_too_old_is_refused(samples):
    with pytest.raises(RecorderError):
        samples.at(3.6, max_age_s=0.5)


def test_the_last_value_is_kept_however_rare_the_source(samples):
    samples.add("much later", 3.0 + 3 * KEPT_S)
    assert samples.at(3.0 + 2 * KEPT_S) == "sent at 3.0"
