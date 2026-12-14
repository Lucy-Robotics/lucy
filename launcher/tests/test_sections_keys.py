from types import SimpleNamespace

import pytest

from launcher import clipboard, tui
from sections_support import (
    KEY_DOWN,
    KEY_LEFT,
    KEY_RESIZE,
    KEY_RIGHT,
    KEY_UP,
    clock,
    draw,
    folded_titles,
    go_to,
    header_row,
    quit,
    robot_rows,
    run,
    state,
)


@pytest.mark.parametrize("key", [ord(" "), ord("\n"), KEY_LEFT])
def test_space_enter_and_left_fold_an_open_header(state, key):
    screen, _ = run(state, go_to(state, "Tools") + [key] + quit())
    assert folded_titles(screen) == ["Tools"]


def test_right_unfolds_a_folded_header(state):
    keys = go_to(state, "Tools") + [KEY_LEFT, KEY_RIGHT] + quit()
    screen, _ = run(state, keys)
    assert folded_titles(screen) == []


def test_space_twice_on_a_header_opens_it_again(state):
    keys = go_to(state, "Tools") + [ord(" "), ord(" ")] + quit()
    screen, _ = run(state, keys)
    assert folded_titles(screen) == []


@pytest.mark.parametrize("key", [ord(" "), KEY_LEFT, KEY_RIGHT])
def test_fold_keys_on_a_header_do_not_toggle_packages(state, key):
    before = {p.id for p in state.packages if p.selected}
    run(state, go_to(state, "Robot") + [key] + quit())
    assert {p.id for p in state.packages if p.selected} == before


def test_enter_on_a_header_does_not_apply(state, monkeypatch):
    applied = []
    monkeypatch.setattr(tui, "apply_changes", lambda s: applied.append(s))
    run(state, go_to(state, "Tools") + [ord("\n")] + quit())
    assert applied == []


@pytest.mark.parametrize("key", [ord(" "), ord("\n")])
def test_space_and_enter_on_a_row_select_and_apply_at_once(state, monkeypatch, key):
    applied = []
    monkeypatch.setattr(tui, "apply_changes", lambda s: applied.append(s))
    _, display = draw(state)
    robot = state.get_by_id("robot_so_arm101")
    was = robot.selected
    run(state, [KEY_DOWN] * display.index(robot) + [key] + quit())
    assert robot.selected is not was and len(applied) == 1


def test_a_refused_toggle_does_not_apply(state, monkeypatch):
    applied = []
    monkeypatch.setattr(tui, "apply_changes", lambda s: applied.append(s))
    run(state, _toggle_warning_keys(state) + quit())
    assert applied == []


def test_the_cursor_is_clamped_after_the_screen_shrinks(state):
    _, display = draw(state)
    keys = [KEY_DOWN] * (len(display) - 1) + [KEY_RESIZE] + quit()
    screen, result = run(state, keys, shrink=(20, 120))
    assert result[0] == "ExitWorkspace"
    row = header_row(screen, "Options")
    assert (row, 0, "> ") in [(y, x, t) for y, x, t, _ in screen.writes]


@pytest.mark.parametrize("height, robot_open", [(16, False), (16, True), (19, True)])
@pytest.mark.parametrize("key", [ord(" "), KEY_RIGHT])
def test_opening_a_section_with_no_room_warns_and_leaves_it_folded(
    state, clock, height, robot_open, key
):
    height += robot_rows(state) if robot_open else 0
    keys = go_to(state, "Tools", height) + [key] + quit()
    screen, _ = run(state, keys, size=(height, 120), clock=clock)
    assert any("Terminal too small to open Tools" in s for s in screen.seen)
    assert "Tools" in folded_titles(screen)


def test_opening_a_section_with_room_shows_no_warning(state, clock):
    keys = go_to(state, "Tools") + [ord(" "), ord(" ")] + quit()
    screen, _ = run(state, keys, clock=clock)
    assert not any("too small" in s for s in screen.seen)
    assert folded_titles(screen) == []


def _up(n):
    return [KEY_UP] * n


def _down(n):
    return [KEY_DOWN] * n


SPACE = ord(" ")


def _squeezed(state, clock, steps):
    keys = [k for step in steps for k in step] + quit()
    return run(state, keys, size=(17, 120), clock=clock)[0]


def _until_open_stack_is_refused():
    return [
        [SPACE],
        _down(4) + [SPACE],
        _up(1) + [SPACE],
        _up(3) + [SPACE],
    ]


def test_at_height_17_opening_backend_is_refused_while_tools_and_options_are_open(
    state, clock
):
    screen = _squeezed(state, clock, _until_open_stack_is_refused())
    assert any("Terminal too small to open Backend" in s for s in screen.seen)
    assert sorted(folded_titles(screen)) == ["Backend", "Control Interfaces", "Robot"]


def test_folding_tools_makes_room_to_open_stack(state, clock):
    steps = _until_open_stack_is_refused() + [_down(3) + [SPACE], _up(3) + [SPACE]]
    screen = _squeezed(state, clock, steps)
    assert sorted(folded_titles(screen)) == ["Control Interfaces", "Robot", "Tools"]


def test_a_taller_terminal_does_not_reopen_sections_folded_for_lack_of_room(
    state, clock
):
    screen, _ = run(
        state, [KEY_RESIZE] + quit(), size=(17, 120), shrink=(40, 120), clock=clock
    )
    assert sorted(folded_titles(screen)) == [
        "Control Interfaces",
        "Options",
        "Robot",
        "Tools",
    ]


def test_shrinking_folds_bottom_up_and_growing_back_keeps_them_folded(state, clock):
    keys = [KEY_RESIZE, KEY_RESIZE] + quit()
    screen, _ = run(
        state,
        keys,
        size=(40, 120),
        shrink=[(19 + robot_rows(state), 120), (40, 120)],
        clock=clock,
    )
    assert sorted(folded_titles(screen)) == ["Options", "Tools"]


def _toggle_warning_keys(state):
    state.toggle = lambda _pkg_id: "Toggle refused"
    _, display = draw(state)
    return [KEY_DOWN] * display.index(state.get_by_id("robot_so_arm101")) + [ord(" ")]


def test_a_toggle_warning_survives_redraw_ticks_and_expires_after_three_seconds(
    state, clock
):
    keys = _toggle_warning_keys(state)
    start = len(keys) - 1
    keys += [("advance", 1), ("advance", 1), ("advance", 1.5), ("advance", 0)]
    screen, _ = run(state, keys + quit(), clock=clock)
    assert all(
        "Toggle refused" in s for s in screen.seen[start + 1 : start + 4]
    )
    assert "Toggle refused" not in screen.seen[start + 5]


def test_the_loop_ticks_while_a_warning_is_showing(state, clock):
    keys = _toggle_warning_keys(state)
    start = len(keys) - 1
    screen, _ = run(state, keys + [("advance", 0)] + quit(), clock=clock)
    assert screen.timeouts[start] == tui.IDLE_POLL_MS
    assert screen.timeouts[start + 1] == tui.REDRAW_INTERVAL_MS


@pytest.mark.parametrize(
    "copied, message",
    [("h\u00e9llo", "Copied 5 chars to clipboard"), ("x", "Copied 1 char to clipboard")],
)
def test_a_mouse_copy_says_how_many_chars_on_the_message_line(
    state, clock, monkeypatch, copied, message
):
    monkeypatch.setattr(
        clipboard.subprocess, "run", lambda *_a, **_k: SimpleNamespace(stdout=copied)
    )
    screen, _ = run(state, [tui.TMUX_COPIED_KEY] + quit(), clock=clock)
    assert screen.seen[1] == message
