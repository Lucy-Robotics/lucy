from __future__ import annotations

import subprocess
from types import SimpleNamespace
from typing import Callable, Optional

from captured_command import CapturedCommands
from progress import Progress, Step, clean_label
from tasks import Task


class Lane:
    """The `log` and `run_command` of one task: it only ever touches the steps it opened.

    Each task of install.py's graph gets its own, so a command output goes to the step of its task
    even while another task has its own step running."""

    def __init__(self, display: Progress, commands: CapturedCommands):
        self.display = display
        self.commands = commands
        self.step: Optional[Step] = None

    def log(self, message: str) -> None:
        """"something ..." opens a step in this lane, anything else is a note above the display."""
        display = self.display
        with display.lock:
            if message.rstrip().endswith("..."):
                self._start(clean_label(message))
                display.record(message, self.step)
            else:
                display.note(message, self.step)

    def run_command(self, command: list[str], check: bool = True, cwd: Optional[str] = None) -> int:
        """The output of the command goes to this lane's running step, not to the terminal."""
        display = self.display
        self.commands.refuse_if_cancelled(command)
        with display.lock:
            if self.step is None or self.step.status != "run":
                self._start(clean_label(" ".join(command[:4])))
            step = self.step
            display.record(f"$ {' '.join(command)}", step)
        if command and command[0] == "sudo":
            with display.suspended():
                code = subprocess.run(command, cwd=cwd, check=False).returncode
        else:
            code = self.commands.run(command, cwd, lambda line: display.ingest(line, step), display.draw)
            display.draw(force=True)  # the last lines may have come inside the frame interval
        if code != 0 and check:
            display.fail(step)
            raise subprocess.CalledProcessError(code, command)
        return code

    def close(self, ok: bool = True) -> None:
        """The task is over: its running step ends too, failed if the task raised."""
        display = self.display
        with display.lock:
            step = self.step
            if step is None or step.status != "run":
                return
            if ok:
                display.finish(step, "ok")
                display.draw(force=True)
            else:
                display.fail(step)

    def _start(self, label: str) -> None:
        self.step = self.display.open_step(label, self.step)


class Lanes:
    def __init__(self, display: Progress):
        self.display = display
        self.commands = CapturedCommands()
        self._lane = Lane(display, self.commands)

    def lane(self) -> Lane:
        """A `log` / `run_command` pair of its own, for one task among those running together."""
        return Lane(self.display, self.commands)

    def log(self, message: str) -> None:
        self._lane.log(message)

    def run_command(self, command: list[str], check: bool = True, cwd: Optional[str] = None) -> int:
        return self._lane.run_command(command, check, cwd)

    def cancel(self) -> None:
        self.display.cancel()
        self.commands.cancel()


def shared_io(run_command: Callable, log: Callable[[str], None]) -> Callable:
    """One lane for every task: the caller's own `run_command` and `log` (no live display)."""
    lane = SimpleNamespace(log=log, run_command=run_command, close=lambda ok: None)
    return lambda: lane


def io_task(name: str, function: Callable, io: Callable, step: str = "", **options) -> Task:
    """A task running `function(run_command, log)` on a lane of its own.

    With the live display a lane is the pair of `log` and `run_command` bound to the steps of
    this task alone, so tasks running together do not share a "current step"."""
    def run():
        lane = io()
        if step:
            lane.log(f"{step} ...")
        try:
            result = function(lane.run_command, lane.log)
        except BaseException:
            lane.close(False)
            raise
        lane.close(True)
        return result
    return Task(name, run, step=step, **options)
