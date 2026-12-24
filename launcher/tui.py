"""Curses TUI rendering and main event loop."""

import os
import time

try:
    import curses
except ImportError:
    curses = None

from .access_urls import access_urls
from .added_modules import switch_to_added, take_switch_request
from .apply import apply_changes, default_robot_selection, restore_selection
from .background_apply import BackgroundApply
from .autostart import autostart
from .choices import is_active, settle_selection
from .clipboard import copied_message
from .config import get_dev_mode, load_config, save_selection
from .constants import (
    MIN_TERM_WIDTH,
    IDLE_POLL_MS,
    REDRAW_INTERVAL_MS,
)
from .domain import export_domain_id, taken_domains
from .preflight import _truthy
from .domain_field import DOMAIN_ROW, domain_step, domain_warning, draw_domain_row
from .sections import (
    SectionRow,
    draw_section_header,
    fold_change,
    fold_to_fit,
    rows_needed,
    section_summary,
)
from .row_bar import init_row_bar, lit_row
from .links import ADD_INTERFACE, ADD_ROBOT, LinkRow, draw_link_row, open_link
from .instance import claim_domains, other_instance_claims, other_instance_domains
from .options import with_focused_options
from .robot_switch import (
    take_backend_request,
    take_restart_request,
    take_robot_request,
    take_stop_request,
)
from .stack_status import clear_stack_status, write_stack_status
from .state import (
    LauncherState,
    StatusPoller,
    _has_unapplied_changes,
    _intended_running,
    _nav_hint,
    _pkg_start_times,
    _pkg_stop_times,
    _crash_hint,
    _stage_hint,
    _status_url,
    get_pkg_status,
)

TMUX_COPIED_KEY = curses.KEY_F12 if curses else None


def _fit(text, room):
    """Shorten a trailing "..."-suffixed stage readout to `room` columns.

    The stage is the last thing on the row and the first to run off the end of a
    terminal at MIN_TERM_WIDTH — where an addstr past the last column raises,
    taking the rest of the row with it. The suffix goes first: it is decoration
    the "n/N" counter already carries, and dropping it is often enough to keep
    the label whole. Only when that is not enough is the label itself cut, with
    the suffix put back to mark the cut — an ASCII "..." and not an ellipsis
    character, because the launcher never calls setlocale() and curses would
    encode one against the C locale's ASCII codec, raising a UnicodeEncodeError
    that is not a curses.error and so not caught below."""
    if len(text) <= room:
        return text
    stripped = text.rstrip(".")
    if len(stripped) <= room:
        return stripped
    return (stripped[: max(0, room - 3)].rstrip(" .") + "...")[:room]


FOOTER = (("Up/Down", "Move"), ("Space/Enter", "Select"), ("Q/X", "Quit"))
SHORT_FOOTER = (("Space/Enter", "Select"), ("Q/X", "Quit"))
QUIT_BOX = ("Quit Lucy?", "", "Stops every Lucy process", "and closes the launcher.", "")
QUIT_KEYS = (("Q/X", "Quit"), ("Esc/N", "Cancel"))
QUIT = [ord(k) for k in "qQxX"]
UNAPPLIED = "Unapplied changes — press Enter to apply"


def _draw_pkg_row(
    stdscr,
    y,
    x,
    prefix,
    indent,
    checkbox,
    name,
    attr,
    status,
    hint="",
    urls=(),
    stage="",
    detail="",
):
    labels = {
        "running": (" [RUNNING]", curses.color_pair(4)),
        "loading": (" [LOADING]", curses.color_pair(1)),
        "stopping": (" [STOPPING]", curses.color_pair(1)),
        "calibration": (" [CALIBRATION]", curses.color_pair(1) | curses.A_BOLD),
        "failed": (" [FAILED]", curses.color_pair(2) | curses.A_BOLD),
        "crashed": (" [CRASHED]", curses.color_pair(2) | curses.A_BOLD),
        "stopped": (" [STOPPED]", curses.A_DIM),
    }
    status_str, status_attr = labels.get(status, ("", curses.A_DIM))
    head = f"{prefix}{indent}{checkbox} "
    room = stdscr.getmaxyx()[1] - x - len(head) - len(status_str) - 1
    base = head + _fit(name, max(room, 0))
    stdscr.addstr(y, x, base, attr)
    col = x + len(base)
    try:
        stdscr.addstr(y, col, status_str, status_attr)
        col += len(status_str)
    except curses.error:
        pass
    if detail and status == "crashed":
        room = stdscr.getmaxyx()[1] - col - 1
        if room > 1:
            text = _fit(f" {detail}", room)
            try:
                stdscr.addstr(y, col, text, curses.color_pair(2))
                col += len(text)
            except curses.error:
                pass
    if stage:
        # Dimmed: the stage is a progress readout, not a state of its own, and
        # must not compete with the status label it trails.
        room = stdscr.getmaxyx()[1] - col - 1
        if room > 1:
            text = _fit(f" {stage}", room)
            try:
                stdscr.addstr(y, col, text, curses.A_DIM)
                col += len(text)
            except curses.error:
                pass
    if urls and status == "running":
        room = stdscr.getmaxyx()[1] - col - 1
        text = _fit(f" ({'  '.join(urls)})", room) if room > 1 else ""
        try:
            stdscr.addstr(y, col, text, curses.color_pair(3))
            col += len(text)
        except curses.error:
            pass
    if hint:
        text = _fit(f" {hint}", stdscr.getmaxyx()[1] - col - 1)
        try:
            stdscr.addstr(y, col, text, curses.color_pair(3))
            col += len(text)
        except curses.error:
            pass


def _keys_text(keys):
    return "  ".join(f" {key}  {label}" for key, label in keys)


def _draw_keys(stdscr, y, x, keys):
    for i, (key, label) in enumerate(keys):
        pill, tail = f" {key} ", f" {label}" + ("  " if i < len(keys) - 1 else "")
        stdscr.addstr(y, x, pill, curses.A_REVERSE | curses.A_BOLD | curses.color_pair(3))
        stdscr.addstr(y, x + len(pill), tail)
        x += len(pill) + len(tail)


def _draw_quit_box(stdscr):
    h, w = stdscr.getmaxyx()
    keys = _keys_text(QUIT_KEYS)
    inner = max(len(keys), *map(len, QUIT_BOX)) + 4
    y = (h - len(QUIT_BOX) - 3) // 2
    x = (w - inner - 2) // 2
    stdscr.addstr(y, x, "┌" + "─" * inner + "┐", curses.A_BOLD)
    for i, line in enumerate(QUIT_BOX, 1):
        attr = curses.A_BOLD | curses.color_pair(2) if i == 1 else curses.A_NORMAL
        stdscr.addstr(y + i, x, "│", curses.A_BOLD)
        stdscr.addstr(y + i, x + 1, line.center(inner), attr)
        stdscr.addstr(y + i, x + 1 + inner, "│", curses.A_BOLD)
    row, left = y + len(QUIT_BOX) + 1, (inner - len(keys)) // 2
    stdscr.addstr(row, x, "│", curses.A_BOLD)
    stdscr.addstr(row, x + 1, " " * left)
    _draw_keys(stdscr, row, x + 1 + left, QUIT_KEYS)
    stdscr.addstr(row, x + 1 + left + len(keys), " " * (inner - left - len(keys)))
    stdscr.addstr(row, x + 1 + inner, "│", curses.A_BOLD)
    stdscr.addstr(row + 1, x, "└" + "─" * inner + "┘", curses.A_BOLD)


def confirm_exit_action(key):
    """While the quit box is up, every other key is ignored: the status rows
    update underneath it on every tick, and no stray keystroke may close it or
    confirm a teardown."""
    if key in QUIT + [ord("y"), ord("Y")]:
        return "confirm"
    if key in (27, ord("n"), ord("N")):
        return "dismiss"
    return "keep"


def draw_too_small_message(stdscr, min_height):
    h, w = stdscr.getmaxyx()
    stdscr.erase()
    message = "Please increase terminal size"
    message2 = f"({MIN_TERM_WIDTH}x{min_height} required)"
    stdscr.addstr(h // 2 - 1, max(0, (w - len(message)) // 2), message, curses.A_BOLD)
    stdscr.addstr(h // 2, max(0, (w - len(message2)) // 2), message2, curses.A_DIM)
    stdscr.refresh()


def _is_backend(p):
    return p.type == "modifier" and not p.requires_pkg and p.section != "tools"


def launch_sections(state, focused_id=None):
    """Sections and their rows; a package's options show while it or one of them has the cursor."""
    robots = [p for p in state.packages if p.type == "modifier" and p.requires_pkg] + [
        ADD_ROBOT
    ]
    backends = [p for p in state.packages if _is_backend(p)]
    interfaces = with_focused_options(
        [p for p in state.packages if p.type == "interface"], state.packages, focused_id
    ) + [ADD_INTERFACE]
    tools = [p for p in state.packages if p.type == "tool" or p.section == "tools"]
    return [
        (SectionRow("Backend", 1), backends),
        (SectionRow("Robot", 1), robots),
        (SectionRow("Control Interfaces", 3), interfaces),
        (SectionRow("Tools", 3), tools),
        (SectionRow("Options", 3), [DOMAIN_ROW]),
    ]


def display_rows(titled, folded):
    rows = []
    for section, items in titled:
        rows += [section] + ([] if section.title in folded else items)
    return rows


def resolve_focus(state, focused, current_idx, folded, height):
    """``(focused row, its index, folded)``. Option rows come and go with the cursor, so
    the cursor follows its row rather than an index; a row that left (folded away) hands
    the cursor to the one now at its index. Folds fit the rows without options: the
    cursor passing over a package must not fold a section for good."""
    folded = fold_to_fit(launch_sections(state), folded, height)
    for _ in range(2):
        rows = display_rows(launch_sections(state, getattr(focused, "id", None)), folded)
        if focused in rows:
            break
        focused = rows[min(current_idx, len(rows) - 1)]
    return focused, rows.index(focused), folded


def draw_tui(
    stdscr,
    state,
    current_idx,
    error_msg,
    status_msg,
    unapplied=False,
    confirm_exit=False,
    folded=frozenset(),
    domain_claims=None,
    focused_id=None,
):
    titled = launch_sections(state, focused_id)
    h, w = stdscr.getmaxyx()
    # Fit without the options under the cursor; rows they push past the screen are clipped.
    fitted = launch_sections(state)
    all_folded = {section.title for section, _ in fitted}
    min_height = rows_needed(fitted, all_folded)
    folded = fold_to_fit(fitted, folded, h)
    display_list = display_rows(titled, folded)
    if h < min_height or w < MIN_TERM_WIDTH:
        draw_too_small_message(stdscr, min_height)
        return None

    stdscr.erase()
    footer = FOOTER if len(_keys_text(FOOTER)) + 3 <= w else SHORT_FOOTER
    _draw_keys(stdscr, h - 1, 2, footer)

    if status_msg:
        stdscr.addstr(h - 2, 2, _fit(status_msg, w - 3), curses.A_BOLD)
    elif error_msg:
        stdscr.addstr(
            h - 2, 2, _fit(f"Warning: {error_msg}", w - 3), curses.color_pair(2)
        )
    elif unapplied:
        stdscr.addstr(h - 2, 2, _fit(UNAPPLIED, w - 3), curses.color_pair(1))

    def screen_for(list_idx):
        return lit_row(stdscr) if current_idx == list_idx else stdscr

    def draw_items(items, offset, x=4):
        nonlocal row
        for i, p in enumerate(items):
            list_idx = offset + i
            if row + i >= h - 2:
                continue
            if isinstance(p, LinkRow):
                draw_link_row(
                    screen_for(list_idx), row + i, x, p, current_idx == list_idx
                )
                continue
            if p is DOMAIN_ROW:
                draw_domain_row(
                    screen_for(list_idx),
                    row + i,
                    4,
                    state,
                    current_idx == list_idx,
                    domain_claims,
                )
                continue
            prefix = "> " if current_idx == list_idx else "  "
            starts_lucy = _is_backend(p) or bool(p.requires_pkg)
            on = is_active(state, p) if starts_lucy else p.selected
            checkbox = "[x]" if on else "[ ]"
            if starts_lucy:
                can_enable = all(
                    dep == "core" or is_active(state, state.get_by_id(dep))
                    for dep in p.dependencies
                )
            else:
                can_enable = all(state.get_by_id(dep).selected for dep in p.dependencies)
            attr = curses.A_NORMAL if can_enable else curses.A_DIM
            indent = "    " if p.subitem or p.type == "option" else ""
            core = state.get_by_id("core")
            starts_core = bool(p.choice) and core is not None and "core" in p.dependencies
            if starts_core:
                core_status = get_pkg_status(core)
                shown = p.is_running or (p.selected and core_status == "stopping")
                status = core_status if shown else "stopped"
                label = status if shown else None
            else:
                status = None if p.type == "option" else get_pkg_status(p)
                label = status if on or status != "stopped" else None
            hint = _nav_hint(p)
            _draw_pkg_row(
                screen_for(list_idx),
                row + i,
                x,
                prefix,
                indent,
                checkbox,
                p.name,
                attr,
                label,
                hint,
                access_urls(p, state),
                _stage_hint(core if starts_core else p, status),
                _crash_hint(p, status),
            )
        row += len(items)

    row = -1
    offset = 0
    for section, items in titled:
        row += 1
        is_folded = section.title in folded
        summary = section_summary(items, state)
        if row < h - 2:
            draw_section_header(
                screen_for(offset),
                row,
                section,
                current_idx == offset,
                is_folded,
                summary,
                _fit,
            )
        row += 1
        offset += 1
        if not is_folded:
            draw_items(items, offset)
            offset += len(items)

    if confirm_exit:
        _draw_quit_box(stdscr)
    stdscr.refresh()
    return display_list


def init_colors():
    foregrounds = (
        -1,
        curses.COLOR_YELLOW,
        curses.COLOR_RED,
        curses.COLOR_CYAN,
        curses.COLOR_GREEN,
    )
    if curses.has_colors():
        for pair, fg in enumerate(foregrounds[1:], 1):
            curses.init_pair(pair, fg, -1)
    init_row_bar(foregrounds)


def main(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(0)
    stdscr.timeout(-1)
    curses.start_color()
    curses.use_default_colors()

    init_colors()

    state = LauncherState(load_config())
    restore_selection(state)
    switch_to_added(state, take_switch_request())
    default_robot_selection(state)
    settle_selection(state)
    claims = other_instance_claims()
    saved_domain = state.domain_id
    state.avoid_domains(set(claims) | taken_domains())
    export_domain_id(state.domain_id)
    claim_domains(state.claimed_domains())
    status_msg = autostart(state, get_dev_mode())
    status_msg_until = time.time() + 3.0 if status_msg else 0.0
    if state.domain_id != saved_domain:
        status_msg = (
            f"{domain_warning(saved_domain, claims)}: switched to {state.domain_id}"
        )
        status_msg_until = time.time() + 8.0

    clear_stack_status()
    poller = StatusPoller(state)
    try:
        return _event_loop(stdscr, state, poller, status_msg, status_msg_until)
    finally:
        poller.stop()
        clear_stack_status()


class PanelOpener:
    def __init__(self):
        self.done = bool(os.environ.get("CI")) or _truthy("LUCY_NO_OPEN")

    def tick(self, state):
        panel = state.get_by_id("control_panel")
        url = _status_url(panel) if panel and panel.ready else ""
        if self.done or not url:
            return None
        self.done = True
        return open_link(LinkRow(panel.name, url))


def _event_loop(stdscr, state, poller, status_msg=None, status_msg_until=0.0):
    """Draw/input loop. Package status arrives from `poller` as finished
    snapshots so no keystroke ever waits on a readiness probe."""
    current_idx = 0
    focused = None
    error_msg = None
    error_until = 0.0
    confirm_exit = False
    folded = set()
    panel_opener = PanelOpener()
    applier = BackgroundApply(lambda s: (apply_changes(s), poller.request_refresh()))
    applying = False

    while True:
        try:
            snapshot = None if applier.busy else poller.take()
            if snapshot is not None:
                state.apply_snapshot(snapshot)
            opened = panel_opener.tick(state)
            if opened:
                status_msg = opened
                status_msg_until = time.time() + 5.0
            write_stack_status(state)
            if take_stop_request():
                applier.wait()
                return "ExitWorkspace", state
            if take_restart_request():
                applier.wait()
                return "RestartWorkspace", state
            switched = take_robot_request(state) or take_backend_request(state)
            if switched:
                applier.request(state)
                save_selection(
                    {p.id for p in state.packages if p.selected}, state.domain_id
                )
                status_msg = f"Control panel switched to {switched.name}"
                status_msg_until = time.time() + 5.0
            if applying and not applier.busy:
                status_msg = None if applier.error else "Configuration Applied!"
                status_msg_until = time.time() + 2.0
                if applier.error:
                    error_msg = f"Apply failed: {applier.error}"
                    error_until = time.time() + 10.0
            applying = applier.busy
            if status_msg and time.time() >= status_msg_until:
                status_msg = None
            height = stdscr.getmaxyx()[0]
            focused, current_idx, folded = resolve_focus(
                state, focused, current_idx, folded, height
            )
            display_list = draw_tui(
                stdscr,
                state,
                current_idx,
                error_msg,
                status_msg,
                _has_unapplied_changes(state),
                confirm_exit,
                folded,
                other_instance_claims(),
                getattr(focused, "id", None),
            )
            if error_msg and time.time() >= error_until:
                error_msg = None
            if display_list is not None:
                current_idx = min(current_idx, len(display_list) - 1)

            if display_list is None:
                stdscr.nodelay(1)
                stdscr.timeout(100)
                key = stdscr.getch()
                if key != curses.KEY_RESIZE:
                    time.sleep(0.1)
                continue

            # A refresh runs every readiness check, ~120ms for core's stages, on
            # the poller thread. Transitions poll at 2Hz to keep the displayed
            # stage current; a settled stack changes only when something breaks.
            if _pkg_start_times or _pkg_stop_times:
                poller.set_interval(0.5)
            elif _intended_running:
                poller.set_interval(5.0)
            else:
                poller.set_interval(None)

            # Statuses also age on their own (LOADING and STOPPING both expire on
            # a clock), so redraw on a short tick whenever anything is live. The
            # redraw is cheap: erase() leaves curses sending only what changed.
            if applying or _intended_running or _pkg_stop_times or status_msg or error_msg:
                stdscr.nodelay(1)
                stdscr.timeout(REDRAW_INTERVAL_MS)
            else:
                stdscr.nodelay(0)
                stdscr.timeout(IDLE_POLL_MS)
            key = stdscr.getch()
            if key == -1 or key == curses.KEY_RESIZE:
                continue

            if confirm_exit:
                action = confirm_exit_action(key)
                if action == "confirm":
                    applier.wait()
                    return "ExitWorkspace", state
                if action == "dismiss":
                    confirm_exit = False
                continue

            current = display_list[current_idx]
            on_domain = current is DOMAIN_ROW
            if isinstance(current, SectionRow):
                fold = fold_change(key, current.title in folded)
                if fold:
                    folded.add(current.title)
                elif fold is False:
                    opened = folded - {current.title}
                    if rows_needed(launch_sections(state), opened) > height:
                        error_msg = f"Terminal too small to open {current.title}"
                        error_until = time.time() + 3.0
                    else:
                        folded = opened
                if fold is not None:
                    continue
            if key == curses.KEY_UP:
                current_idx = (current_idx - 1) % len(display_list)
                focused = display_list[current_idx]
            elif key == curses.KEY_DOWN:
                current_idx = (current_idx + 1) % len(display_list)
                focused = display_list[current_idx]
            elif isinstance(current, LinkRow) and key in (ord(" "), ord("\n")):
                status_msg = open_link(current)
                status_msg_until = time.time() + 5.0
            elif on_domain and (step := domain_step(key)):
                state.step_domain(step, other_instance_domains())
                claim_domains(state.claimed_domains())
            elif key in (ord(" "), ord("\n")):
                if not on_domain:
                    error_msg = state.toggle(current.id)
                    error_until = time.time() + 3.0
                    if error_msg:
                        continue
                applier.request(state)
                applying = True
                claim_domains(state.claimed_domains())
                save_selection(
                    {p.id for p in state.packages if p.selected}, state.domain_id
                )
                status_msg = "Applying..."
                status_msg_until = time.time() + 60.0
            elif key == TMUX_COPIED_KEY:
                status_msg = copied_message()
                status_msg_until = time.time() + 2.0
            elif key in QUIT:
                confirm_exit = True

        except curses.error:
            time.sleep(0.1)
            continue
