# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import sys

import glfw
from lucy_mujoco import main
import pytest


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="only Linux has displays to lose"
)
def test_a_display_that_no_longer_answers_is_no_screen(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":4242")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert not main._has_screen()


@pytest.mark.parametrize("window", [None, object()])
def test_a_screen_is_a_display_that_opens_a_window(monkeypatch, window):
    calls = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(glfw, "init", lambda: True)
    monkeypatch.setattr(glfw, "window_hint", lambda *hint: calls.append(hint))
    monkeypatch.setattr(glfw, "create_window", lambda *_: window)
    monkeypatch.setattr(glfw, "terminate", lambda: calls.append("terminate"))
    assert main._has_screen() == (window is not None)
    assert calls == [(glfw.VISIBLE, glfw.FALSE), "terminate"]
