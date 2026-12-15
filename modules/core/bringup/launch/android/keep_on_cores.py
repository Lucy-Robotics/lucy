# Copyright 2026 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.


import ctypes
import os
import signal
import subprocess
import sys
import threading

REPIN_PERIOD_S = 2.0
PR_SET_PDEATHSIG = 1


def _die_with_parent() -> None:
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGTERM)


def descendants(pid: int) -> list[int]:
    """Every process below ``pid``: lucy_control_supervisor starts the control processes."""
    children: dict[int, list[int]] = {}
    for stat in os.listdir("/proc"):
        if not stat.isdigit():
            continue
        try:
            with open(f"/proc/{stat}/stat") as f:
                ppid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            continue
        children.setdefault(ppid, []).append(int(stat))
    found, todo = [], [pid]
    while todo:
        for child in children.get(todo.pop(), []):
            found.append(child)
            todo.append(child)
    return found


def tracer(pid: int) -> int:
    """Return the proot that traces ``pid`` (0 outside proot)."""
    try:
        with open(f"/proc/{pid}/status") as f:
            return tracer_pid(f.read())
    except OSError:
        return 0


def tracer_pid(status: str) -> int:
    for line in status.splitlines():
        if line.startswith("TracerPid:"):
            return int(line.split()[1])
    return 0


def repin(pid: int, cores: set[int]) -> None:
    processes = [pid, *descendants(pid)]
    # proot serves every system call of the container from one thread: pinning the
    # processes alone leaves them waiting on a proot that Android keeps on slow cores.
    processes += {t for t in map(tracer, processes) if t}
    for process in processes:
        try:
            tids = os.listdir(f"/proc/{process}/task")
        except OSError:
            continue
        for tid in tids:
            try:
                os.sched_setaffinity(int(tid), cores)
            except OSError:
                continue


def run(cores: set[int], command: list[str], period_s: float = REPIN_PERIOD_S) -> int:
    child = subprocess.Popen(command, preexec_fn=_die_with_parent)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda signum, _frame: child.send_signal(signum))
    stopped = threading.Event()

    def keep_pinned():
        repin(child.pid, cores)
        while not stopped.wait(period_s):
            repin(child.pid, cores)

    threading.Thread(target=keep_pinned, daemon=True).start()
    code = child.wait()
    stopped.set()
    return code if code >= 0 else 128 - code


def main(argv: list[str]) -> int:
    cores = {int(core) for core in argv[0].split(",")}
    return run(cores, argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
