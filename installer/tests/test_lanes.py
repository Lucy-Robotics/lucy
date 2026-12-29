import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from progress_support import last_frame, make, py  # noqa: E402
from terminal_text import ANSI_RE  # noqa: E402


def together(*jobs):
    """Run each callable in its own thread and wait for all of them."""
    import threading

    threads = [threading.Thread(target=job) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)


def test_two_lanes_keep_their_own_current_step_and_output():
    ui, _ = make()
    first, second = ui.lane(), ui.lane()
    first.log("Panel ...")
    second.log("ROS ...")
    first.run_command(py("print('from the panel')"))
    second.run_command(py("print('from ros')"))
    assert [s.label for s in ui.display.steps] == ["Panel", "ROS"]
    assert list(ui.display.steps[0].recent) == ["from the panel"] and list(ui.display.steps[1].recent) == ["from ros"]
    assert [s.status for s in ui.display.steps] == ["run", "run"]  # opening ROS did not end the panel step


def test_a_lane_only_ends_its_own_steps():
    ui, _ = make()
    first, second = ui.lane(), ui.lane()
    first.log("A ...")
    second.log("B ...")
    first.log("A2 ...")
    assert [s.status for s in ui.display.steps] == ["ok", "run", "run"]
    first.close(True)
    assert [s.status for s in ui.display.steps] == ["ok", "run", "ok"]


def test_the_frame_shows_both_running_steps_with_their_own_log_lines():
    ui, screen = make()
    first, second = ui.lane(), ui.lane()
    first.log("Panel ...")
    second.log("ROS ...")
    first.run_command(py("print('yarn line')"))
    second.run_command(py("print('colcon line')"))
    frame = last_frame(screen)
    rows = [i for i, line in enumerate(frame) if re.search(r"[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏] \d/\d", line)]
    assert len(rows) == 2
    assert "yarn line" in frame[rows[0] + 1] and "colcon line" in frame[rows[1] + 1]
    assert sum("yarn line" in line for line in frame) == 1 and sum("colcon line" in line for line in frame) == 1


def test_commands_running_together_do_not_mix_their_lines(tmp_path):
    ui, _ = make(tmp_path)
    lanes = [ui.lane(), ui.lane()]
    for name, lane in zip("ab", lanes):
        lane.log(f"Task {name} ...")

    def run(name, lane):
        return lambda: lane.run_command(py(f"for i in range(200): print('{name}', i, flush=True)"))

    together(*(run(name, lane) for name, lane in zip("ab", lanes)))
    for step, name in zip(ui.display.steps, "ab"):
        assert step.tail and all(line.startswith(name + " ") for line in step.tail)
    ui.display.close()
    text = (tmp_path / "install.log").read_text()
    assert "[Task a] a 199" in text and "[Task b] b 199" in text
    assert "[Task a] b " not in text and "[Task b] a " not in text


def test_cancel_kills_every_running_command_and_what_they_started():
    import os
    import threading
    import time

    ui, _ = make()
    lanes = [ui.lane(), ui.lane()]
    outcome = []
    child = ("import subprocess, sys, time; "
             "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
             "print(p.pid, flush=True); time.sleep(60)")

    def run(lane):
        def go():
            lane.log("Long ...")
            try:
                lane.run_command(py(child))
            except BaseException as exc:
                outcome.append(type(exc))
        return go

    threads = [threading.Thread(target=run(lane)) for lane in lanes]
    for thread in threads:
        thread.start()
    deadline = time.time() + 20
    while time.time() < deadline and not (len(ui.display.steps) == 2 and all(s.tail for s in ui.display.steps)):
        time.sleep(0.02)
    pids = [int(s.tail[0]) for s in ui.display.steps]
    ui.cancel()
    for thread in threads:
        thread.join(20)
    assert not any(thread.is_alive() for thread in threads)
    assert outcome == [subprocess.CalledProcessError] * 2
    time.sleep(0.2)
    for pid in pids:
        with pytest.raises(OSError):
            os.kill(pid, 0)  # the grandchild went too: it was in the killed session
    assert all(s.status == "cancel" for s in ui.display.steps)
    assert ui.display._failed is None  # killed is not failed


def test_a_command_started_after_cancel_never_runs(tmp_path):
    ui, _ = make()
    lane = ui.lane()
    lane.log("Late ...")
    ui.cancel()
    with pytest.raises(RuntimeError):
        lane.run_command(py(f"open({str(tmp_path / 'ran')!r}, 'w')"))
    assert not (tmp_path / "ran").exists()


def test_the_first_failure_is_the_one_reported_not_the_branch_it_cancelled(tmp_path):
    import threading
    import time

    ui, screen = make(tmp_path)
    broken, long = ui.lane(), ui.lane()
    broken.log("Broken branch ...")
    long.log("Long branch ...")
    started = threading.Event()

    def run_long():
        started.set()
        try:
            long.run_command(py("print('long branch output', flush=True); import time; time.sleep(60)"))
        except subprocess.CalledProcessError:
            pass

    thread = threading.Thread(target=run_long)
    thread.start()
    started.wait(10)
    deadline = time.time() + 20
    while not ui.display.steps[1].tail and time.time() < deadline:
        time.sleep(0.02)
    with pytest.raises(subprocess.CalledProcessError):
        broken.run_command(py("print('broken branch output'); raise SystemExit(4)"))
    ui.cancel()  # what the scheduler does next
    thread.join(20)
    ui.display.close()
    out = ANSI_RE.sub("", screen.getvalue())
    assert [s.status for s in ui.display.steps] == ["fail", "cancel"]
    assert "Step failed: Broken branch" in out and "broken branch output" in out
    assert "Step failed: Long branch" not in out
    assert out.rsplit("Step failed", 1)[1].count("long branch output") == 0


def test_a_task_that_raises_without_a_command_marks_its_step_failed():
    ui, screen = make()
    lane = ui.lane()
    lane.log("Checking ...")
    lane.close(False)
    ui.display.close()
    assert ui.display.steps[0].status == "fail" and "Step failed: Checking" in ANSI_RE.sub("", screen.getvalue())


def test_concurrent_writers_leave_a_whole_frame_on_screen():
    ui, screen = make()
    lanes = [ui.lane() for _ in range(4)]
    for number, lane in enumerate(lanes):
        lane.log(f"Task {number} ...")
    together(*(lambda lane=lane: [lane.run_command(py("print('line')")) for _ in range(5)] for lane in lanes))
    frame = last_frame(screen)
    assert ui.display._height == len(frame)  # what the next redraw will climb over is what is there
    assert "\n".join(frame).count("Lucy") == 1
