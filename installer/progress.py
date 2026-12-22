"""Live terminal display for `lucy install`: one global bar, one bar per step, four log lines.

    Lucy  [██████████░░░░░░░░░░]  3/6 steps  00:42

    ✔ 1/6 Checking free disk space    [████████████████████]  0s
    ✔ 2/6 Pixi install                [████████████████████]  14s
    ⠙ 3/6 Building ROS workspace      [██████████░░░░░░░░░░]  42/87  8s
        │ [42/87] Building CXX object src/foo.cpp.o
        │ [43/87] Linking CXX executable bridge

install.py hands `Progress.run_command` and `Progress.log` to `run_flow`, which already takes
both: a `log("... ...")` line (ending in "...") opens a step, any other log line is printed
above the display, and every command runs with its output captured instead of inherited.

Tasks that run together each get a `Progress.lane()`: its own `log` and `run_command`, bound to
the steps that lane opened, so several steps can be running at once. Every change of state and
every write to the terminal goes through one lock: the display counts the lines it drew, and
two writers interleaving would leave a line of the old frame behind.

Only the standard library: install.py runs on the system Python, before Pixi exists.
Without a terminal (CI, pipes, `--plain`, LUCY_PLAIN=1) `Progress.usable()` is False and
install.py keeps its line-by-line output.
"""

from __future__ import annotations

import os
import queue
import re
import signal
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from collections import deque
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator, Optional, TextIO

LOG_LINES = 4  # lines of output shown under the running step
TAIL_LINES = 40  # lines of the failed step reprinted at the end
FRAME_INTERVAL = 0.05  # seconds between two redraws while output flows

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
FRACTION_RE = re.compile(r"^\s*\[(\d+)/(\d+)\]")  # ninja "[42/87] ...", yarn "[1/4] ..."
PACKAGE_DONE_RE = re.compile(r"^Finished\s+<<<\s+\S+")  # colcon, one per package
NOTICE_RE = re.compile(r"\b(warning|error)s?\b", re.IGNORECASE)
LINE_SPLIT_RE = re.compile(rb"[\r\n]+")

UTF8_GLYPHS = {"ok": "✔", "fail": "✘", "cancel": "–", "full": "█", "empty": "░", "bar": "│", "spin": "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", "cut": "…"}
ASCII_GLYPHS = {"ok": "v", "fail": "x", "cancel": "-", "full": "#", "empty": "-", "bar": "|", "spin": "|/-\\", "cut": "~"}


def enable_ansi() -> bool:
    """Turn on ANSI escape sequences in the Windows console; True when they work."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))  # VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        return False


def char_width(char: str) -> int:
    """Terminal columns taken by one character: 0 for combining marks, 2 for wide ones and emoji."""
    if unicodedata.category(char) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") or ord(char) >= 0x1F000 else 1


def fit(text: str, room: int, cut: str = "…") -> str:
    """`text` as one printable line of at most `room` columns.

    Tabs become spaces and other control characters are dropped, then wide characters are
    counted for what they take. A line that wrapped would make the display one line taller
    than it counts, and the next redraw would leave its top line behind."""
    text = "".join(c if c >= " " and c != "\x7f" else " " if c == "\t" else "" for c in text.expandtabs(4))
    width = sum(char_width(c) for c in text)
    if width <= room:
        return text
    kept, used = [], 0
    for char in text:
        step = char_width(char)
        if used + step > room - 1:
            break
        kept.append(char)
        used += step
    return "".join(kept) + cut


def display_width(text: str) -> int:
    return sum(char_width(c) for c in text)


def clock_text(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}" if seconds >= 60 else f"{seconds}s"


def clean_label(message: str) -> str:
    label = message.strip()
    label = label.removesuffix("...").rstrip()
    return label.removeprefix("install:").strip() or "step"




class Cancelled(RuntimeError):
    """A command was asked for, or was running, when the install was cancelled."""


class Step:
    def __init__(self, label: str, started: float):
        self.label = label
        self.started = started
        self.ended: Optional[float] = None
        self.status = "run"  # run | ok | fail | cancel
        self.done = 0  # "[done/total]" lines seen
        self.total = 0
        self.packages = 0  # colcon packages finished
        self.recent: deque[str] = deque(maxlen=LOG_LINES)
        self.tail: deque[str] = deque(maxlen=TAIL_LINES)

    def fraction(self) -> Optional[float]:
        """Known progress in 0..1, or None when the command does not report any."""
        if self.status == "ok":
            return 1.0
        return self.done / self.total if self.total else None

    def elapsed(self, now: float) -> float:
        return (self.ended if self.ended is not None else now) - self.started


class Lane:
    """The `log` and `run_command` of one task: it only ever touches the steps it opened.

    Each task of install.py's graph gets its own, so a command output goes to the step of its task
    even while another task has its own step running."""

    def __init__(self, ui: "Progress"):
        self.ui = ui
        self.step: Optional[Step] = None

    def log(self, message: str) -> None:
        """"something ..." opens a step in this lane, anything else is a note above the display."""
        ui = self.ui
        with ui._lock:
            if message.rstrip().endswith("..."):
                self._start(clean_label(message))
                ui._record(message, self.step)
            else:
                ui._record(message, self.step)
                ui._erase()
                ui._write(message + "\n")
                ui._draw(force=True)

    def run_command(self, command: list[str], check: bool = True, cwd: Optional[str] = None) -> int:
        """The output of the command goes to this lane's running step, not to the terminal."""
        ui = self.ui
        if ui._cancelled:
            raise Cancelled(" ".join(command[:3]))
        with ui._lock:
            if self.step is None or self.step.status != "run":
                self._start(clean_label(" ".join(command[:4])))
            step = self.step
            ui._record(f"$ {' '.join(command)}", step)
        if command and command[0] == "sudo":
            code = ui._passthrough(command, cwd)
        else:
            code = ui._captured(command, cwd, step)
        if code != 0 and check:
            ui._fail(step)
            raise subprocess.CalledProcessError(code, command)
        return code

    def close(self, ok: bool = True) -> None:
        """The task is over: its running step ends too, failed if the task raised."""
        ui = self.ui
        with ui._lock:
            step = self.step
            if step is None or step.status != "run":
                return
            if ok:
                ui._finish(step, "ok")
                ui._draw(force=True)
            else:
                ui._fail(step)

    def _start(self, label: str) -> None:
        ui = self.ui
        with ui._lock:
            if self.step is not None and self.step.status == "run":
                ui._finish(self.step, "ok")
            self.step = Step(label, ui.clock())
            ui.steps.append(self.step)
            ui._draw(force=True)


class Progress:
    def __init__(
        self,
        estimated_steps: int,
        *,
        stream: Optional[TextIO] = None,
        log_path: Optional[Path | str] = None,
        clock: Callable[[], float] = time.monotonic,
        columns: Optional[Callable[[], tuple[int, int]]] = None,
    ):
        self.stream = stream or sys.stdout
        self.estimated = max(1, estimated_steps)
        self.clock = clock
        self._size = columns or (lambda: tuple(shutil.get_terminal_size((100, 30))))
        self.steps: list[Step] = []
        self.started = clock()
        self._lock = threading.RLock()  # state and screen: every change and every write
        self._height = 0  # lines of the display currently on screen
        self._last_draw = 0.0
        self._failed: Optional[Step] = None  # the first step that failed, the one whose tail is shown
        self._suspended = 0
        self._closed = False
        self._cancelled = False
        self._processes: set[subprocess.Popen] = set()
        self._notices: dict[str, None] = {}
        encoding = (getattr(self.stream, "encoding", None) or "").lower().replace("-", "")
        self.glyphs = UTF8_GLYPHS if encoding == "utf8" else ASCII_GLYPHS
        self.colour = not os.environ.get("NO_COLOR")
        self.log_path = Path(log_path) if log_path else None
        self._log_file: Optional[TextIO] = None
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_file = open(self.log_path, "w", encoding="utf-8", errors="replace")
            self._record(f"# lucy install, {datetime.now():%Y-%m-%d %H:%M:%S}")
        self._lane = Lane(self)  # what `log` and `run_command` below use
        self._write("\x1b[?25l")  # hide the cursor while the display is live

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

    def lane(self) -> Lane:
        """A `log` / `run_command` pair of its own, for one task among those running together."""
        return Lane(self)

    def log(self, message: str) -> None:
        """install.py's `log`: "something ..." opens a step, anything else is a note."""
        self._lane.log(message)

    def run_command(self, command: list[str], check: bool = True, cwd: Optional[str] = None) -> int:
        """install.py's `run_command`, with the output shown in the display instead of inherited."""
        return self._lane.run_command(command, check, cwd)

    @contextmanager
    def suspended(self) -> Iterator[None]:
        """Clear the display and show the cursor, for a prompt or a program that needs the terminal."""
        with self._lock:
            self._erase()
            self._write("\x1b[?25h")
            self._suspended += 1
        try:
            yield
        finally:
            with self._lock:
                self._suspended -= 1
                self._write("\x1b[?25l")
                self._draw(force=True)

    def suspending(self, function: Callable) -> Callable:
        """Wrap `function` (an input() prompt, a direct print) so it runs with the display suspended."""
        def wrapper(*args, **kwargs):
            with self.suspended():
                return function(*args, **kwargs)
        return wrapper

    def cancel(self) -> None:
        """Kill every command still running, and refuse new ones. Safe to call from any thread."""
        with self._lock:
            self._cancelled = True
            processes = list(self._processes)
        for process in processes:
            self._kill(process)

    def close(self) -> None:
        """Final frame, cursor back, and the tail of the failed step with the full log's path."""
        with self._lock:
            if self._closed:
                return
            for step in self.steps:
                if step.status == "run":
                    self._finish(step, "cancel" if self._failed or self._cancelled else "ok")
            self._draw(force=True)
            self._closed = True
            self._write("\x1b[?25h")
            if self._notices:
                self._write("\nWarnings and errors:\n")
                for line in self._notices:
                    self._write(f"{line}\n")
            if self._failed is not None:
                self._write(f"\n{self._paint('31', f'Step failed: {self._failed.label}')}\n")
                for line in self._failed.tail:
                    self._write(f"{line}\n")
            if self.log_path:
                self._write(f"Full log: {self.log_path}\n")
            if self._log_file:
                self._log_file.close()
                self._log_file = None
            self.stream.flush()

    # --- steps -------------------------------------------------------------------------

    def _finish(self, step: Step, status: str) -> None:
        step.status = status
        step.ended = self.clock()

    def _fail(self, step: Step) -> None:
        """The step's command failed. The first failure is the one reported: what it then made
        us kill ends with an exit code too, and is only cancelled."""
        with self._lock:
            if self._cancelled:
                self._finish(step, "cancel")
            else:
                self._finish(step, "fail")
                if self._failed is None:
                    self._failed = step
            self._draw(force=True)

    def _ingest(self, line: str, step: Step) -> None:
        line = ANSI_RE.sub("", line).rstrip()
        if not line.strip():
            return
        with self._lock:
            self._record(line, step)
            if NOTICE_RE.search(line):
                self._notices[line.strip()] = None
            step.recent.append(line)
            step.tail.append(line)
            match = FRACTION_RE.match(line)
            if match and 0 < int(match[2]) and int(match[1]) <= int(match[2]):
                step.done, step.total = int(match[1]), int(match[2])
            elif PACKAGE_DONE_RE.match(line):
                step.packages += 1

    def _record(self, text: str, step: Optional[Step] = None) -> None:
        """One line in the log file, with the label of its step when several run together."""
        with self._lock:
            if self._log_file:
                prefix = f"[{step.label}] " if step is not None else ""
                self._log_file.write(prefix + ANSI_RE.sub("", text) + "\n")
                self._log_file.flush()

    # --- running commands --------------------------------------------------------------

    def _passthrough(self, command: list[str], cwd: Optional[str]) -> int:
        with self.suspended():
            return subprocess.run(command, cwd=cwd, check=False).returncode

    def _captured(self, command: list[str], cwd: Optional[str], step: Step) -> int:
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        # Its own session: nothing it spawns is left behind by cancel(), and Ctrl-C reaches only us.
        # Nothing it runs can ask a question anyway, its output is not on the screen.
        group = {"start_new_session": True} if sys.platform != "win32" else {}
        with self._lock:
            if self._cancelled:
                raise Cancelled(" ".join(command[:3]))
            process = subprocess.Popen(
                command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, bufsize=0, **group
            )
            self._processes.add(process)
        lines: queue.Queue[Optional[str]] = queue.Queue()
        reader = threading.Thread(target=self._pump, args=(process.stdout, lines), daemon=True)
        reader.start()
        try:
            while True:
                try:
                    item = lines.get(timeout=0.1)
                except queue.Empty:
                    self._draw()  # keeps the spinner and the clocks moving
                    continue
                if item is None:
                    break
                self._ingest(item, step)
                self._draw()
            self._draw(force=True)  # the last lines may have come inside the frame interval
            return process.wait()
        except BaseException:
            self._kill(process)
            raise
        finally:
            reader.join(timeout=1)
            if process.stdout:
                process.stdout.close()
            with self._lock:
                self._processes.discard(process)

    @staticmethod
    def _kill(process: subprocess.Popen) -> None:
        """Kill the command and what it started."""
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                               capture_output=True, check=False)
            else:
                os.killpg(process.pid, signal.SIGKILL)  # it leads its own session
        except (ProcessLookupError, PermissionError, OSError):
            pass
        try:
            process.kill()
        except OSError:
            pass

    @staticmethod
    def _pump(stream, lines: "queue.Queue[Optional[str]]") -> None:
        """Cut the child's output into lines at \\n and \\r (progress bars rewrite one line)."""
        pending = b""
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            *complete, pending = LINE_SPLIT_RE.split(pending + chunk)
            for piece in complete:
                lines.put(piece.decode("utf-8", errors="replace"))
        if pending:
            lines.put(pending.decode("utf-8", errors="replace"))
        lines.put(None)

    # --- drawing -----------------------------------------------------------------------

    def _write(self, text: str) -> None:
        with self._lock:
            self.stream.write(text)
            self.stream.flush()

    def _erase(self) -> None:
        with self._lock:
            if self._height:
                self._write(f"\x1b[{self._height}A\r\x1b[J")
                self._height = 0

    def _draw(self, force: bool = False) -> None:
        with self._lock:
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
        total = max(self.estimated, len(self.steps))
        finished = sum(1 for s in self.steps if s.status == "ok")
        partial = sum(s.fraction() or 0.0 for s in self.steps if s.status == "run")
        return min(1.0, (finished + partial) / total)

    def _frame(self, now: float) -> list[str]:
        columns, rows = self._size()
        columns = max(columns, 40)
        bar_width = 20 if columns >= 70 else 10
        total = max(self.estimated, len(self.steps))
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
        over = [s for s in self.steps if s.status != "run"]
        room = rows - 3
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
        extra = ""
        if step.status != "ok":
            if step.total:
                extra = f"{step.done}/{step.total}  "
            elif step.packages:
                extra = f"{step.packages} pkgs  "
        fraction = step.fraction()
        if fraction is None and step.status in ("fail", "cancel"):
            fraction = 0.0  # a step that is over stops moving
        bar = self._bar(fraction, bar_width, now)
        index = f"{number}/{total}".ljust(index_width)
        return f"{icon} {index} {label} [{bar}]  {extra}{clock_text(step.elapsed(now))}"
