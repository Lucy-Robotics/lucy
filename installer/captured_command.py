from __future__ import annotations

import os
import queue
import re
import signal
import subprocess
import sys
import threading
from typing import Callable, Optional

LINE_SPLIT_RE = re.compile(rb"[\r\n]+")
IDLE_INTERVAL = 0.1  # seconds without output before `on_idle` is called


class Cancelled(RuntimeError):
    """A command was asked for, or was running, when the install was cancelled."""


class CapturedCommands:
    def __init__(self):
        self._lock = threading.Lock()
        self._processes: set[subprocess.Popen] = set()
        self.cancelled = False

    def refuse_if_cancelled(self, command: list[str]) -> None:
        if self.cancelled:
            raise Cancelled(" ".join(command[:3]))

    def cancel(self) -> None:
        """Kill every command still running, and refuse new ones. Safe to call from any thread."""
        with self._lock:
            self.cancelled = True
            processes = list(self._processes)
        for process in processes:
            kill(process)

    def run(self, command: list[str], cwd: Optional[str], on_line: Callable[[str], None],
            on_idle: Callable[[], None]) -> int:
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        # Its own session: nothing it spawns is left behind by cancel(), and Ctrl-C reaches only us.
        # Nothing it runs can ask a question anyway, its output is not on the screen.
        group = {"start_new_session": True} if sys.platform != "win32" else {}
        with self._lock:
            self.refuse_if_cancelled(command)
            process = subprocess.Popen(
                command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, bufsize=0, **group
            )
            self._processes.add(process)
        lines: queue.Queue[Optional[str]] = queue.Queue()
        reader = threading.Thread(target=pump, args=(process.stdout, lines), daemon=True)
        reader.start()
        try:
            while True:
                try:
                    item = lines.get(timeout=IDLE_INTERVAL)
                except queue.Empty:
                    on_idle()
                    continue
                if item is None:
                    break
                on_line(item)
            return process.wait()
        except BaseException:
            kill(process)
            raise
        finally:
            reader.join(timeout=1)
            if process.stdout:
                process.stdout.close()
            with self._lock:
                self._processes.discard(process)


def kill(process: subprocess.Popen) -> None:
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


def pump(stream, lines: "queue.Queue[Optional[str]]") -> None:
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
