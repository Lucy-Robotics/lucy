"""Live terminal display for `lucy install`: one global bar, one bar per step, four log lines.

    Lucy  [██████████░░░░░░░░░░]  3/6 steps  00:42

    ✔ 1/6 Checking free disk space    [████████████████████]  0s
    ✔ 2/6 Pixi install                [████████████████████]  14s
    ⠙ 3/6 Building ROS workspace      [██████████░░░░░░░░░░]  42/87  8s
        │ [42/87] Building CXX object src/foo.cpp.o
        │ [43/87] Linking CXX executable bridge

install.py hands the `run_command` and `log` of lanes.py to `run_flow`: a `log("... ...")` line
(ending in "...") opens a step, any other log line is printed above the display, and every
command runs with its output captured instead of inherited.

Tasks that run together each write through a lane of their own (lanes.py), bound to the steps
that lane opened, so several steps can be running at once. Every change of state and every write
to the terminal goes through `lock`: the display counts the lines it drew, and two writers
interleaving would leave a line of the old frame behind.

Only the standard library: install.py runs on the system Python, before Pixi exists.
Without a terminal (CI, pipes, `--plain`, LUCY_PLAIN=1) `Progress.usable()` is False and
install.py keeps its line-by-line output. With LUCY_PROGRESS=json, `ReportedProgress` prints the same
steps as JSON lines: lucyd keeps them, and the Control Panel draws them.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import sys
import threading
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator, Optional, Sequence, TextIO

from place import ROOT
from terminal_text import ANSI_RE, clock_text, display_width, enable_ansi, fit

INSTALL_LOG = ROOT / ".lucy" / "install.log"  # another Lucy of this computer can update at the same time
LOG_LINES = 4  # lines of output shown under the running step
TAIL_LINES = 40  # lines of the failed step reprinted at the end
FRAME_INTERVAL = 0.05  # seconds between two redraws while output flows
REPORT_INTERVAL = 0.5  # seconds between two JSON lines while output flows
REPORTED_ERRORS = 5
# control_panel/src/Services/lucyd/progress.ts reads it; UnitDetail::printed (lucyd-proto) and UnitLogTail.cs leave it out.
REPORT_PREFIX = "progress: "

FRACTION_RE = re.compile(r"^\s*\[(\d+)/(\d+)\]")  # ninja "[42/87] ...", yarn "[1/4] ..."
PACKAGES_RE = re.compile(r"^Packages to compile: (\d+)")  # colcon_prune_stale.py and packages.py, before colcon
PACKAGE_DONE_RE = re.compile(r"^Finished\s+<<<\s+(\S+)")  # colcon, one per package
# "RequestError" counts as an error; the crate "thiserror" and the flag "-Werror" do not.
NOTICE_RE = re.compile(r"\b(warning|error|(?-i:[A-Z]\w*Error))s?\b", re.IGNORECASE)
STACK_FRAME_RE = re.compile(r"\s+at ")  # of Node

UTF8_GLYPHS = {"wait": "○", "ok": "✔", "fail": "✘", "cancel": "–", "full": "█", "empty": "░", "bar": "│", "spin": "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", "cut": "…"}
ASCII_GLYPHS = {"wait": "o", "ok": "v", "fail": "x", "cancel": "-", "full": "#", "empty": "-", "bar": "|", "spin": "|/-\\", "cut": "~"}


def clean_label(message: str) -> str:
    label = message.strip()
    label = label.removesuffix("...").rstrip()
    return label.removeprefix("install:").strip() or "step"




class Step:
    def __init__(self, label: str):
        self.label = label
        self.started = 0.0
        self.ended: Optional[float] = None
        self.status = "wait"  # wait | run | ok | fail | cancel
        self.done = 0
        self.total = 0  # 0 when the command does not say
        self.compiled: Optional[set[str]] = None  # colcon packages finished: a second try finishes them again
        self.recent: deque[str] = deque(maxlen=LOG_LINES)
        self.tail: deque[str] = deque(maxlen=TAIL_LINES)
        self.errors: dict[str, None] = {}
        self.is_in_error = False  # the indented lines after an error tell its cause

    def fraction(self) -> Optional[float]:
        """Known progress in 0..1, or None when the command does not report any."""
        if self.status == "ok":
            return 1.0
        return self.done / self.total if self.total else None

    def count(self) -> str:
        if self.status == "ok":
            return ""
        return f"{self.done}/{self.total}" if self.total else ""

    def elapsed(self, now: float) -> float:
        return (self.ended if self.ended is not None else now) - self.started


class Progress:
    def __init__(
        self,
        planned: Sequence[str] = (),
        *,
        stream: Optional[TextIO] = None,
        log_path: Optional[Path | str] = None,
        clock: Callable[[], float] = time.monotonic,
        columns: Optional[Callable[[], tuple[int, int]]] = None,
    ):
        self.stream = stream or sys.stdout
        self.clock = clock
        self._size = columns or (lambda: tuple(shutil.get_terminal_size((100, 30))))
        self.steps = [Step(label) for label in planned]
        self.started = clock()
        self.lock = threading.RLock()  # state and screen: every change and every write
        self._height = 0  # lines of the display currently on screen
        self._last_draw = 0.0
        self._failed: Optional[Step] = None  # the first step that failed, the one whose tail is shown
        self._suspended = 0
        self._closed = False
        self._cancelled = False
        self._notices: dict[str, None] = {}
        encoding = (getattr(self.stream, "encoding", None) or "").lower().replace("-", "")
        self.glyphs = UTF8_GLYPHS if encoding == "utf8" else ASCII_GLYPHS
        self.colour = not os.environ.get("NO_COLOR")
        self.log_path = Path(log_path) if log_path else None
        self._log_file: Optional[TextIO] = None
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_file = open(self.log_path, "w", encoding="utf-8", errors="replace")
            self.record(f"# lucy install, {datetime.now():%Y-%m-%d %H:%M:%S}")
        self._show_cursor(False)  # while the display is live

    # --- entry points used by install.py -----------------------------------------------

    @staticmethod
    def usable(stream: Optional[TextIO] = None) -> bool:
        """True on an interactive terminal that understands ANSI, unless LUCY_PLAIN is set."""
        stream = stream or sys.stdout
        if os.environ.get("LUCY_PLAIN", "").strip().lower() in ("1", "true", "yes"):
            return False
        if os.environ.get("TERM") == "dumb" or not getattr(stream, "isatty", lambda: False)():
            return False
        return enable_ansi()

    @contextmanager
    def suspended(self) -> Iterator[None]:
        """Clear the display and show the cursor, for a prompt or a program that needs the terminal."""
        with self.lock:
            self._erase()
            self._show_cursor(True)
            self._suspended += 1
        try:
            yield
        finally:
            with self.lock:
                self._suspended -= 1
                self._show_cursor(False)
                self.draw(force=True)

    def suspending(self, function: Callable) -> Callable:
        """Wrap `function` (an input() prompt, a direct print) so it runs with the display suspended."""
        def wrapper(*args, **kwargs):
            with self.suspended():
                return function(*args, **kwargs)
        return wrapper

    def cancel(self) -> None:
        with self.lock:
            self._cancelled = True

    def close(self) -> None:
        """Final frame, cursor back, and the tail of the failed step with the full log's path."""
        with self.lock:
            if self._closed:
                return
            for step in self.steps:
                if step.status == "run":
                    self.finish(step, "cancel" if self._failed or self._cancelled else "ok")
            self.draw(force=True)
            self._closed = True
            self._show_cursor(True)
            self._reprint()
            if self.log_path:
                self._write(f"Full log: {self.log_path}\n")
            if self._log_file:
                self._log_file.close()
                self._log_file = None
            self.stream.flush()

    def _reprint(self) -> None:
        """The output the frame did not leave on the screen: the warnings, and the end of the failed step."""
        if self._notices:
            self._write("\nWarnings and errors:\n")
            for line in self._notices:
                self._write(f"{line}\n")
        if self._failed is not None:
            self._write(f"\n{self._paint('31', f'Step failed: {self._failed.label}')}\n")
            for line in self._failed.tail:
                self._write(f"{line}\n")

    # --- steps -------------------------------------------------------------------------

    def open_step(self, label: str, previous: Optional[Step] = None) -> Step:
        with self.lock:
            if previous is not None and previous.status == "run":
                self.finish(previous, "ok")
            waiting = [step for step in self.steps if step.status == "wait"]
            step = next((step for step in waiting if step.label == label), None)
            if step is None:
                step = Step(label)
                self.steps.insert(self.steps.index(waiting[0]) if waiting else len(self.steps), step)
            step.status, step.started = "run", self.clock()
            self.draw(force=True)
            return step

    def note(self, message: str, step: Optional[Step] = None) -> None:
        with self.lock:
            self.record(message, step)
            self._erase()
            self._write(message + "\n")
            self.draw(force=True)

    def finish(self, step: Step, status: str) -> None:
        step.status = status
        step.ended = self.clock()

    def fail(self, step: Step) -> None:
        """The step's command failed. The first failure is the one reported: what it then made
        us kill ends with an exit code too, and is only cancelled."""
        with self.lock:
            if self._cancelled:
                self.finish(step, "cancel")
            else:
                self.finish(step, "fail")
                if self._failed is None:
                    self._failed = step
            self.draw(force=True)

    def ingest(self, line: str, step: Step) -> None:
        line = ANSI_RE.sub("", line).rstrip()
        if not line.strip():
            return
        with self.lock:
            self.record(line, step)
            notice = NOTICE_RE.search(line)
            if notice:
                self._notices[line.strip()] = None
            step.is_in_error = (
                bool(notice) and notice[0].lower().endswith("error")  # "errors" only counts them: "Failed with errors"
                or step.is_in_error and line[0].isspace() and not STACK_FRAME_RE.match(line))
            if step.is_in_error:
                step.errors[line.strip()] = None
            step.recent.append(line)
            step.tail.append(line)
            if match := PACKAGES_RE.match(line):
                step.done, step.total, step.compiled = 0, int(match[1]), set()
            elif step.compiled is not None:
                if match := PACKAGE_DONE_RE.match(line):
                    step.compiled.add(match[1])
                    step.done = min(len(step.compiled), step.total)
            elif (match := FRACTION_RE.match(line)) and 0 < int(match[2]) and int(match[1]) <= int(match[2]):
                step.done, step.total = int(match[1]), int(match[2])
            self.draw()

    def record(self, text: str, step: Optional[Step] = None) -> None:
        """One line in the log file, with the label of its step when several run together."""
        with self.lock:
            if self._log_file:
                prefix = f"[{step.label}] " if step is not None else ""
                self._log_file.write(prefix + ANSI_RE.sub("", text) + "\n")
                self._log_file.flush()

    # --- drawing -----------------------------------------------------------------------

    def _write(self, text: str) -> None:
        with self.lock:
            self.stream.write(text)
            self.stream.flush()

    def _show_cursor(self, visible: bool) -> None:
        self._write("\x1b[?25h" if visible else "\x1b[?25l")

    def _erase(self) -> None:
        with self.lock:
            if self._height:
                self._write(f"\x1b[{self._height}A\r\x1b[J")
                self._height = 0

    def draw(self, force: bool = False) -> None:
        with self.lock:
            if self._suspended or self._closed:
                return
            now = self.clock()
            if not force and now - self._last_draw < FRAME_INTERVAL:
                return
            self._last_draw = now
            lines = self._frame(now)
            up = f"\x1b[{self._height}A" if self._height else ""
            self._write(f"{up}\r\x1b[J" + "\n".join(lines) + "\n")
            self._height = len(lines)

    def _paint(self, code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.colour else text

    def _bar(self, fraction: Optional[float], width: int, now: float) -> str:
        full, empty = self.glyphs["full"], self.glyphs["empty"]
        if fraction is not None:
            filled = round(max(0.0, min(1.0, fraction)) * width)
            return full * filled + empty * (width - filled)
        block = max(3, width // 5)  # unknown progress: a block bouncing along the bar
        span = width - block
        position = int(now * 12) % (2 * span) if span > 0 else 0
        position = position if position <= span else 2 * span - position
        return empty * position + full * block + empty * (width - block - position)

    def overall(self) -> float:
        """Share of the work done: the finished steps plus what the running ones report."""
        finished = sum(1 for s in self.steps if s.status == "ok")
        partial = sum(s.fraction() or 0.0 for s in self.steps if s.status == "run")
        return (finished + partial) / max(1, len(self.steps))

    def _frame(self, now: float) -> list[str]:
        columns, rows = self._size()
        columns = max(columns, 40)
        bar_width = 20 if columns >= 70 else 10
        total = len(self.steps)
        finished = sum(1 for s in self.steps if s.status == "ok")
        head = (f"Lucy  [{self._bar(self.overall(), bar_width, now)}]  {finished}/{total} steps  "
                f"{clock_text(now - self.started)}")
        lines = [self._paint("1", head), ""]

        index_width = len(f"{total}/{total}")
        longest = max((display_width(s.label) for s in self.steps), default=10)
        label_width = max(10, min(longest, columns - bar_width - index_width - 30))

        # The room left (header, blank line and a margin taken off) is shared: the steps that are
        # over take a line each and fold into one line when they are too many; what remains is
        # split between the running ones, each a line and up to LOG_LINES of its output.
        running = [s for s in self.steps if s.status == "run"]
        over = [s for s in self.steps if s.status not in ("wait", "run")]
        waiting = len(self.steps) - len(running) - len(over)
        room = rows - 3
        if waiting + len(over) + len(running) * (1 + LOG_LINES) <= room:
            room -= waiting
        else:
            waiting = 0
        over_room = max(1, room - len(running) * (1 + LOG_LINES))
        hidden: set[int] = set()
        if len(over) > over_room:
            hidden = {id(s) for s in over[: len(over) - max(0, over_room - 1)]}
            lines.append(self._paint("2", f"  ... {len(hidden)} earlier steps done"))
        shown_over = len(over) - len(hidden) + (1 if hidden else 0)
        per_step = max(1, min(LOG_LINES, (room - shown_over) // len(running) - 1)) if running else 0

        for number, step in enumerate(self.steps, start=1):
            if id(step) in hidden:
                continue
            if step.status == "wait":
                if waiting:
                    lines.append(self._paint("2", f"{self.glyphs['wait']} {f'{number}/{total}'.ljust(index_width)} {fit(step.label, label_width, self.glyphs['cut'])}"))
                continue
            lines.append(self._step_line(step, number, total, index_width, label_width, bar_width, now))
            if step.status == "run":
                for text in list(step.recent)[-per_step:]:
                    lines.append(self._paint("2", f"    {self.glyphs['bar']} {fit(text, columns - 10, self.glyphs['cut'])}"))
        return lines

    def _step_line(self, step: Step, number: int, total: int, index_width: int, label_width: int,
                   bar_width: int, now: float) -> str:
        glyphs = self.glyphs
        if step.status == "ok":
            icon = self._paint("32", glyphs["ok"])
        elif step.status == "fail":
            icon = self._paint("31", glyphs["fail"])
        elif step.status == "cancel":
            icon = self._paint("33", glyphs["cancel"])
        else:
            spin = glyphs["spin"]
            icon = self._paint("36", spin[int(now * 10) % len(spin)])
        label = fit(step.label, label_width, glyphs["cut"])
        label += " " * (label_width - display_width(label))
        extra = f"{step.count()}  " if step.count() else ""
        fraction = step.fraction()
        if fraction is None and step.status in ("fail", "cancel"):
            fraction = 0.0  # a step that is over stops moving
        bar = self._bar(fraction, bar_width, now)
        index = f"{number}/{total}".ljust(index_width)
        return f"{icon} {index} {label} [{bar}]  {extra}{clock_text(step.elapsed(now))}"


class ReportedProgress(Progress):
    """The output as it comes, and one JSON line each time the steps change, instead of a frame."""

    def __init__(self, planned: Sequence[str] = (), **options):
        self._reported = ""
        super().__init__(planned, **options)

    def _show_cursor(self, visible: bool) -> None:
        pass

    def _reprint(self) -> None:
        pass  # the log already has every line

    def ingest(self, line: str, step: Step) -> None:
        text = ANSI_RE.sub("", line).rstrip()
        with self.lock:
            if text:
                self._write(f"{text}\n")
            super().ingest(line, step)

    def draw(self, force: bool = False) -> None:
        with self.lock:
            now = self.clock()
            if self._closed or (not force and now - self._last_draw < REPORT_INTERVAL):
                return
            self._last_draw = now
            steps = [{"label": step.label, "status": step.status, "fraction": step.fraction(), "count": step.count(),
                      "lines": list(step.recent) if step.status == "run" else []} for step in self.steps]
            errors = list(self._failed.errors)[:REPORTED_ERRORS] if self._failed else []
            report = json.dumps({"steps": steps, "errors": errors})
            if report != self._reported:
                self._reported = report
                self._write(f"{REPORT_PREFIX}{report}\n")


def interrupt_once(*_) -> None:
    """`pixi run` passes on the SIGTERM its command already got: a second one would cut the end of the commands short."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise KeyboardInterrupt


def display_class() -> Optional[type[Progress]]:
    """The display that fits who reads the output; None for plain lines."""
    if os.environ.get("LUCY_PROGRESS") == "json":
        # lucyd stops an update with SIGTERM: as Ctrl-C, it also ends the commands, each in its own session.
        signal.signal(signal.SIGTERM, interrupt_once)
        sys.stdout.reconfigure(encoding="utf-8")  # what lucyd reads; a pipe on Windows is cp1252
        return ReportedProgress
    return Progress if Progress.usable() else None
