# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import sys

from lucy_mujoco import main
import pytest


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="only Linux has displays to lose"
)
def test_a_display_that_no_longer_answers_is_no_screen(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":4242")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert not main._has_screen()
