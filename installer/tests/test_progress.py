"""Tests for the live display of `lucy install` (installer/progress.py)."""

import io
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

import install  # noqa: E402
import lucy_cli  # noqa: E402
from progress import ANSI_RE, Progress, clean_label, display_width, fit  # noqa: E402


class Screen(io.StringIO):
    encoding = "utf-8"


def make(tmp_path=None, steps=4):
    screen = Screen()
    log_path = tmp_path / "install.log" if tmp_path else None
    return Progress(steps, stream=screen, log_path=log_path, columns=lambda: (100, 30)), screen


def last_frame(screen) -> list[str]:
    """What the terminal shows after the last redraw (the text after the last erase)."""
    text = screen.getvalue().replace("\x1b[?25l", "").replace("\x1b[?25h", "")
    frame = text.rsplit("\x1b[J", 1)[-1]
    return ANSI_RE.sub("", frame).splitlines()


def py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_a_log_ending_in_dots_opens_a_step_and_other_logs_are_notes():
    ui, screen = make()
    ui.log("Checking free disk space on /ws ...")
    ui.log("NOTE: something to read")
    ui.log("install: Pixi install (RoboStack) ...")
    assert [s.label for s in ui.steps] == ["Checking free disk space on /ws", "Pixi install (RoboStack)"]
    assert [s.status for s in ui.steps] == ["ok", "run"]
    assert "NOTE: something to read" in screen.getvalue()


def test_clean_label():
    assert clean_label("install: tmux not found ... ") == "tmux not found"
    assert clean_label("...") == "step"


def test_the_display_keeps_only_the_last_four_lines_of_the_running_step(tmp_path):
    ui, _ = make(tmp_path)
    ui.log("Printing ...")
    ui.run_command(py("print('\\n'.join(f'line {i}' for i in range(10)))"))
    ui.close()
    assert list(ui.steps[0].recent) == ["line 6", "line 7", "line 8", "line 9"]
    assert "line 0" in (tmp_path / "install.log").read_text()  # the full output is kept in the log


def test_only_the_running_step_shows_log_lines():
    ui, screen = make()
    ui.log("First ...")
    ui.run_command(py("print('from first')"))
    ui.log("Second ...")
    ui.run_command(py("print('from second')"))
    frame = "\n".join(last_frame(screen))
    assert "from second" in frame and "from first" not in frame
    assert re.search(r"✔ 1/4 First", frame) and re.search(r"2/4 Second", frame)


def test_the_step_bar_follows_ninja_and_yarn_counters():
    ui, _ = make()
    ui.log("Building ...")
    ui.run_command(py("print('[1/4] a'); print('[3/4] b')"))
    step = ui.steps[0]
    assert (step.done, step.total) == (3, 4) and step.fraction() == 0.75


def test_colcon_finished_packages_are_counted():
    ui, _ = make()
    ui.log("Building ...")
    ui.run_command(py("print('Starting >>> a'); print('Finished <<< a [1s]'); print('Finished <<< b [2s]')"))
    assert ui.steps[0].packages == 2


def test_carriage_return_progress_lines_are_split():
    ui, _ = make()
    ui.log("Downloading ...")
    ui.run_command(py("import sys; sys.stdout.write('10%\\r50%\\r100%\\n')"))
    assert list(ui.steps[0].recent) == ["10%", "50%", "100%"]


def test_ansi_colours_in_the_output_are_stripped():
    ui, _ = make()
    ui.log("Coloured ...")
    ui.run_command(py("print('\\x1b[31mred\\x1b[0m')"))
    assert list(ui.steps[0].recent) == ["red"]


def test_a_failing_command_raises_and_close_prints_the_tail_and_the_log_path(tmp_path):
    ui, screen = make(tmp_path)
    ui.log("Breaking ...")
    with pytest.raises(subprocess.CalledProcessError) as caught:
        ui.run_command(py("print('boom detail'); raise SystemExit(3)"))
    assert caught.value.returncode == 3
    ui.close()
    out = ANSI_RE.sub("", screen.getvalue())
    assert "✘" in out and "Step failed: Breaking" in out and "boom detail" in out
    assert f"Full log: {tmp_path / 'install.log'}" in out


def test_a_warning_from_a_successful_step_is_reprinted_whole_at_the_end(tmp_path):
    ui, screen = make(tmp_path)
    ui.log("Building ...")
    warning = "CMake Warning at src/foo/CMakeLists.txt:12 (find_package): " + "x" * 150
    ui.run_command(py(f"print({warning!r}); print('all good')"))
    ui.close()
    out = ANSI_RE.sub("", screen.getvalue())
    end = out[out.rindex("Warnings and errors:"):]
    assert f"\n{warning}\n" in end and "all good" not in end
    assert f"Full log: {tmp_path / 'install.log'}" in end


def test_check_false_returns_the_exit_code_without_failing_the_step():
    ui, _ = make()
    ui.log("Optional ...")
    assert ui.run_command(py("raise SystemExit(5)"), check=False) == 5
    ui.close()
    assert ui.steps[0].status == "ok"


def test_a_command_without_a_log_gets_its_own_step():
    ui, _ = make()
    ui.run_command(py("pass"))
    assert len(ui.steps) == 1


def test_the_total_grows_when_more_steps_show_up_than_estimated():
    ui, screen = make(steps=1)
    for name in ("A", "B", "C"):
        ui.log(f"{name} ...")
    ui.close()
    assert "3/3 steps" in "\n".join(last_frame(screen))


def test_the_display_redraws_in_place():
    ui, screen = make()
    ui.log("One ...")
    ui.log("Two ...")
    assert re.search(r"\x1b\[\d+A", screen.getvalue())


def test_suspended_clears_the_display_and_redraws_after():
    ui, screen = make()
    ui.log("Asking ...")
    height = ui._height
    with ui.suspended():
        assert ui._height == 0
    assert ui._height == height
    assert "\x1b[?25h" in screen.getvalue()


def test_wrapped_prompts_run_with_the_display_suspended():
    ui, _ = make()
    ui.log("Asking ...")
    seen = []
    wrapped = ui.suspending(lambda *a: seen.append(ui._height) or True)
    assert wrapped("tmux") is True and seen == [0]


def test_long_lines_are_cut_to_the_terminal_width():
    ui, screen = make()
    ui.log("Wide ...")
    ui.run_command(py("print('x' * 500)"))
    assert all(len(line) < 100 for line in last_frame(screen))


def test_older_steps_are_folded_when_the_terminal_is_short():
    screen = Screen()
    ui = Progress(30, stream=screen, columns=lambda: (100, 14))
    for number in range(12):
        ui.log(f"Step {number} ...")
    frame = last_frame(screen)
    assert len(frame) < 14 and any("earlier steps done" in line for line in frame)


def test_usable_is_false_without_a_terminal_or_with_lucy_plain(monkeypatch):
    assert Progress.usable(io.StringIO()) is False

    class Tty(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.delenv("LUCY_PLAIN", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr("progress.enable_ansi", lambda: True)
    assert Progress.usable(Tty()) is True
    monkeypatch.setenv("LUCY_PLAIN", "1")
    assert Progress.usable(Tty()) is False


def test_estimate_steps_follows_the_flags(monkeypatch):
    monkeypatch.setattr(install.sys, "platform", "linux")
    for flag in ("LUCY_BUILD_REALSENSE", "LUCY_SKIP_WARM_UP", "LUCY_SKIP_FIRMWARE_SETUP"):
        monkeypatch.delenv(flag, raising=False)
    assert install.estimate_steps("install", True, False, ["core"]) == 2
    assert install.estimate_steps("install", False, True, ["core"]) == 5
    assert install.estimate_steps("install", False, False, ["core", "hardware"]) == 6
    assert install.estimate_steps("repair", False, False, ["core"]) == 8


def test_estimate_steps_counts_the_steps_that_open_only_on_some_setups(monkeypatch):
    for flag in ("LUCY_BUILD_REALSENSE", "LUCY_SKIP_WARM_UP", "LUCY_SKIP_FIRMWARE_SETUP"):
        monkeypatch.delenv(flag, raising=False)
    modules = ["core", "hardware"]
    monkeypatch.setattr(install.sys, "platform", "darwin")
    assert install.estimate_steps("install", False, False, modules) == 7
    monkeypatch.setenv("LUCY_SKIP_WARM_UP", "1")
    assert install.estimate_steps("install", False, False, modules) == 6
    monkeypatch.setattr(install.sys, "platform", "linux")
    monkeypatch.setenv("LUCY_BUILD_REALSENSE", "1")
    assert install.estimate_steps("install", False, False, modules) == 7
    monkeypatch.setenv("LUCY_SKIP_FIRMWARE_SETUP", "1")
    assert install.estimate_steps("install", False, False, modules) == 6


def fake_flow(seen):
    def flow(root, mode, **kwargs):
        seen.update(kwargs)
        return {"modules": ["core"], "warnings": []}
    return flow


def test_install_keeps_its_line_by_line_output_with_the_plain_flag(monkeypatch):
    seen = {}
    monkeypatch.setattr(install, "run_flow", fake_flow(seen))
    monkeypatch.setattr(install.Progress, "usable", staticmethod(lambda stream=None: True))
    assert install.main(["--plain", "--skip-build", "--modules", "core"]) == 0
    assert "run_command" not in seen and "log" not in seen


def test_install_uses_the_display_on_a_terminal(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(install, "run_flow", fake_flow(seen))
    monkeypatch.setattr(install.Progress, "usable", staticmethod(lambda stream=None: True))
    monkeypatch.setattr(install.Path, "home", staticmethod(lambda: tmp_path))
    # main() wraps these two for the prompts; monkeypatch restores the originals afterwards.
    monkeypatch.setattr(install, "confirm_install", install.confirm_install)
    monkeypatch.setattr(install, "print_prerequisite_report", install.print_prerequisite_report)
    assert install.main(["--skip-build", "--modules", "core"]) == 0
    assert callable(seen["run_command"]) and callable(seen["log"])
    assert (tmp_path / ".cache" / "lucy" / "install.log").is_file()


def test_lucy_cli_passes_plain_to_install_py(monkeypatch):
    calls = []
    monkeypatch.setattr(lucy_cli, "install_py", lambda *a: calls.append(list(a)) or 0)
    assert lucy_cli.main(["install", "--plain"]) == 0
    assert lucy_cli.main(["install"]) == 0
    assert calls == [["--plain"], []]


def test_fit_counts_what_tabs_and_wide_characters_take():
    assert fit("a\tb", 20) == "a   b"
    assert display_width(fit("🔍 Resolving packages... " * 5, 30)) <= 30
    assert display_width(fit("漢字" * 40, 31)) <= 31
    assert fit("short", 20) == "short"
    assert "\x1b" not in fit("a\x1bb\x07c", 20)


def test_no_line_of_the_display_can_wrap_the_terminal():
    """A wrapped line makes the display taller than it counts and the next redraw leaves
    its first line behind: that was the second 'Lucy' bar above the steps."""
    ui, screen = make()
    ui.log("Firmware toolchain (pixi run firmware-setup) ...")
    ui.run_command(py("print('\\t\\t\\tinfo: downloading component \\U0001F50D ' + 'rust-std ' * 30)"))
    ui.run_command(py("print('漢字' * 60)"))
    assert all(display_width(line) < 100 for line in last_frame(screen))


# --- steps running together ------------------------------------------------------------------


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
    assert [s.label for s in ui.steps] == ["Panel", "ROS"]
    assert list(ui.steps[0].recent) == ["from the panel"] and list(ui.steps[1].recent) == ["from ros"]
    assert [s.status for s in ui.steps] == ["run", "run"]  # opening ROS did not end the panel step


def test_a_lane_only_ends_its_own_steps():
    ui, _ = make()
    first, second = ui.lane(), ui.lane()
    first.log("A ...")
    second.log("B ...")
    first.log("A2 ...")
    assert [s.status for s in ui.steps] == ["ok", "run", "run"]
    first.close(True)
    assert [s.status for s in ui.steps] == ["ok", "run", "ok"]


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
    for step, name in zip(ui.steps, "ab"):
        assert step.tail and all(line.startswith(name + " ") for line in step.tail)
    ui.close()
    text = (tmp_path / "install.log").read_text()
    assert "[Task a] a 199" in text and "[Task b] b 199" in text
    assert "[Task a] b " not in text and "[Task b] a " not in text


def test_no_line_is_wider_than_the_terminal_with_several_steps_running():
    ui, screen = make()
    lanes = [ui.lane() for _ in range(3)]
    noise = ["\\t\\t\\tinfo: \\U0001F50D rust-std " * 20, "漢字" * 80, "x" * 400]
    for number, (lane, line) in enumerate(zip(lanes, noise)):
        lane.log(f"Wide task number {number} with a rather long label to be cut in the end ...")
        lane.run_command(py(f"print('{line}')"))
    assert all(display_width(line) < 100 for line in last_frame(screen))


def test_the_height_is_shared_between_the_running_steps_and_folds_the_finished_ones():
    screen = Screen()
    ui = Progress(30, stream=screen, columns=lambda: (100, 16))
    for number in range(6):
        ui.log(f"Done {number} ...")
    lanes = [ui.lane(), ui.lane()]
    for number, lane in enumerate(lanes):
        lane.log(f"Running {number} ...")
        lane.run_command(py("print('\\n'.join(f'out {i}' for i in range(10)))"))
    frame = last_frame(screen)
    assert len(frame) <= 16 - 1 and any("earlier steps done" in line for line in frame)
    assert sum("out 9" in line for line in frame) == 2  # each running step keeps its newest line


def test_the_overall_bar_counts_finished_steps_and_the_fractions_of_running_ones():
    ui, screen = make(steps=4)
    done, a, b = ui.lane(), ui.lane(), ui.lane()
    done.log("Done ...")
    done.close(True)
    a.log("A ...")
    a.run_command(py("print('[1/2] half way')"))
    b.log("B ...")
    b.run_command(py("print('[1/4] a quarter')"))
    assert ui.overall() == pytest.approx((1 + 0.5 + 0.25) / 4)
    assert "1/4 steps" in last_frame(screen)[0]
    b.close(True)
    assert ui.overall() == pytest.approx((1 + 0.5 + 1) / 4)


def test_the_overall_bar_never_goes_past_full():
    ui, _ = make(steps=1)
    for name in "ABC":
        lane = ui.lane()
        lane.log(f"{name} ...")
        lane.run_command(py("print('[9/9] done')"))
    assert ui.overall() <= 1.0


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
    while time.time() < deadline and not (len(ui.steps) == 2 and all(s.tail for s in ui.steps)):
        time.sleep(0.02)
    pids = [int(s.tail[0]) for s in ui.steps]
    ui.cancel()
    for thread in threads:
        thread.join(20)
    assert not any(thread.is_alive() for thread in threads)
    assert outcome == [subprocess.CalledProcessError] * 2
    time.sleep(0.2)
    for pid in pids:
        with pytest.raises(OSError):
            os.kill(pid, 0)  # the grandchild went too: it was in the killed session
    assert all(s.status == "cancel" for s in ui.steps)
    assert ui._failed is None  # killed is not failed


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
    while not ui.steps[1].tail and time.time() < deadline:
        time.sleep(0.02)
    with pytest.raises(subprocess.CalledProcessError):
        broken.run_command(py("print('broken branch output'); raise SystemExit(4)"))
    ui.cancel()  # what the scheduler does next
    thread.join(20)
    ui.close()
    out = ANSI_RE.sub("", screen.getvalue())
    assert [s.status for s in ui.steps] == ["fail", "cancel"]
    assert "Step failed: Broken branch" in out and "broken branch output" in out
    assert "Step failed: Long branch" not in out
    assert out.rsplit("Step failed", 1)[1].count("long branch output") == 0


def test_a_task_that_raises_without_a_command_marks_its_step_failed():
    ui, screen = make()
    lane = ui.lane()
    lane.log("Checking ...")
    lane.close(False)
    ui.close()
    assert ui.steps[0].status == "fail" and "Step failed: Checking" in ANSI_RE.sub("", screen.getvalue())


def test_concurrent_writers_leave_a_whole_frame_on_screen():
    ui, screen = make()
    lanes = [ui.lane() for _ in range(4)]
    for number, lane in enumerate(lanes):
        lane.log(f"Task {number} ...")
    together(*(lambda lane=lane: [lane.run_command(py("print('line')")) for _ in range(5)] for lane in lanes))
    frame = last_frame(screen)
    assert ui._height == len(frame)  # what the next redraw will climb over is what is there
    assert "\n".join(frame).count("Lucy") == 1
