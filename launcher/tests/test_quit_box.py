import pytest

from launcher import tui
from sections_support import KEY_DOWN, run, state

ESC = 27


def _texts(screen):
    return [t for _, _, t, _ in screen.writes]


def _box_open(screen):
    return any("Quit Lucy?" in t for t in _texts(screen))


def _stays_open(state, keys):
    with pytest.raises(AssertionError, match="scripted keys exhausted"):
        run(state, keys)


@pytest.mark.parametrize("key", "qQxX")
def test_q_or_x_opens_a_quit_box_that_says_quitting_stops_lucy(state, key, monkeypatch):
    frames = []
    monkeypatch.setattr(tui, "draw_tui", _recording(tui.draw_tui, frames))
    _stays_open(state, [ord(key)])
    assert _box_open(frames[-1])
    assert "Stops every Lucy process" in " ".join(_texts(frames[-1]))


@pytest.mark.parametrize(
    "first, again", [("q", "q"), ("Q", "q"), ("x", "x"), ("X", "X"), ("q", "x")]
)
def test_pressing_q_or_x_again_quits_and_stops_lucy(state, first, again):
    _, result = run(state, [ord(first), ord(again)])
    assert result[0] == "ExitWorkspace"


@pytest.mark.parametrize("cancel", [ESC, ord("n"), ord("N")])
def test_esc_or_n_closes_the_box_and_keeps_the_launcher_open(
    state, cancel, monkeypatch
):
    frames = []
    monkeypatch.setattr(tui, "draw_tui", _recording(tui.draw_tui, frames))
    _stays_open(state, [ord("q"), cancel])
    assert _box_open(frames[-2])
    assert not _box_open(frames[-1])


def test_other_keys_are_ignored_while_the_box_is_open(state, monkeypatch):
    frames = []
    monkeypatch.setattr(tui, "draw_tui", _recording(tui.draw_tui, frames))
    selected = {p.id for p in state.packages if p.selected}
    _stays_open(state, [ord("q"), KEY_DOWN, ord(" "), ord("\n"), ord("a")])
    assert _box_open(frames[-1])
    assert {p.id for p in state.packages if p.selected} == selected
    assert len({frame.current for frame in frames}) == 1


def test_esc_outside_the_box_neither_opens_it_nor_quits(state, monkeypatch):
    frames = []
    monkeypatch.setattr(tui, "draw_tui", _recording(tui.draw_tui, frames))
    _stays_open(state, [ESC])
    assert not any(_box_open(frame) for frame in frames)


class _Frame:
    def __init__(self, writes, current):
        self.writes, self.current = list(writes), current


def _recording(draw, frames):
    def wrapper(stdscr, state, current_idx, *args, **kwargs):
        result = draw(stdscr, state, current_idx, *args, **kwargs)
        frames.append(_Frame(stdscr.writes, current_idx))
        return result

    return wrapper
