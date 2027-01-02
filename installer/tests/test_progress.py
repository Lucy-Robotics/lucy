import io
import json
import os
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
from progress import REPORT_PREFIX, Progress, ReportedProgress, clean_label  # noqa: E402
from lanes import Lanes  # noqa: E402
from terminal_text import ANSI_RE, display_width  # noqa: E402


from progress_support import Screen, last_frame, make, py  # noqa: E402

def test_a_log_ending_in_dots_opens_a_step_and_other_logs_are_notes():
    ui, screen = make()
    ui.log("Checking free disk space on /ws ...")
    ui.log("NOTE: something to read")
    ui.log("install: Pixi install (RoboStack) ...")
    assert [s.label for s in ui.display.steps] == ["Checking free disk space on /ws", "Pixi install (RoboStack)"]
    assert [s.status for s in ui.display.steps] == ["ok", "run"]
    assert "NOTE: something to read" in screen.getvalue()


def test_clean_label():
    assert clean_label("install: tmux not found ... ") == "tmux not found"
    assert clean_label("...") == "step"


def test_the_display_keeps_only_the_last_four_lines_of_the_running_step(tmp_path):
    ui, _ = make(tmp_path)
    ui.log("Printing ...")
    ui.run_command(py("print('\\n'.join(f'line {i}' for i in range(10)))"))
    ui.display.close()
    assert list(ui.display.steps[0].recent) == ["line 6", "line 7", "line 8", "line 9"]
    assert "line 0" in (tmp_path / "install.log").read_text()  # the full output is kept in the log


def test_only_the_running_step_shows_log_lines():
    ui, screen = make(planned=["First", "Second", "Third", "Fourth"])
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
    step = ui.display.steps[0]
    assert (step.done, step.total) == (3, 4) and step.fraction() == 0.75


def test_colcon_finished_packages_are_counted():
    ui, _ = make()
    ui.log("Building ...")
    ui.run_command(py("print('Packages to compile: 4'); print('Finished <<< a [1s]'); print('[1/9] of the compiler');"
                      "print('Finished <<< b [2s]'); print('Finished <<< a [0s]')"))
    step = ui.display.steps[0]
    assert (step.count(), step.fraction()) == ("2/4", 0.5), "a second try of colcon finishes the same packages again"


def test_carriage_return_progress_lines_are_split():
    ui, _ = make()
    ui.log("Downloading ...")
    ui.run_command(py("import sys; sys.stdout.write('10%\\r50%\\r100%\\n')"))
    assert list(ui.display.steps[0].recent) == ["10%", "50%", "100%"]


def test_ansi_colours_in_the_output_are_stripped():
    ui, _ = make()
    ui.log("Coloured ...")
    ui.run_command(py("print('\\x1b[31mred\\x1b[0m')"))
    assert list(ui.display.steps[0].recent) == ["red"]


def test_a_failing_command_raises_and_close_prints_the_tail_and_the_log_path(tmp_path):
    ui, screen = make(tmp_path)
    ui.log("Breaking ...")
    with pytest.raises(subprocess.CalledProcessError) as caught:
        ui.run_command(py("print('boom detail'); raise SystemExit(3)"))
    assert caught.value.returncode == 3
    ui.display.close()
    out = ANSI_RE.sub("", screen.getvalue())
    assert "✘" in out and "Step failed: Breaking" in out and "boom detail" in out
    assert f"Full log: {tmp_path / 'install.log'}" in out


def test_a_warning_from_a_successful_step_is_reprinted_whole_at_the_end(tmp_path):
    ui, screen = make(tmp_path)
    ui.log("Building ...")
    warning = "CMake Warning at src/foo/CMakeLists.txt:12 (find_package): " + "x" * 150
    ui.run_command(py(f"print({warning!r}); print('all good')"))
    ui.display.close()
    out = ANSI_RE.sub("", screen.getvalue())
    end = out[out.rindex("Warnings and errors:"):]
    assert f"\n{warning}\n" in end and "all good" not in end
    assert f"Full log: {tmp_path / 'install.log'}" in end


def test_check_false_returns_the_exit_code_without_failing_the_step():
    ui, _ = make()
    ui.log("Optional ...")
    assert ui.run_command(py("raise SystemExit(5)"), check=False) == 5
    ui.display.close()
    assert ui.display.steps[0].status == "ok"


def test_a_command_without_a_log_gets_its_own_step():
    ui, _ = make()
    ui.run_command(py("pass"))
    assert len(ui.display.steps) == 1


def test_the_total_grows_when_more_steps_show_up_than_planned():
    ui, screen = make(planned=["A"])
    for name in ("A", "B", "C"):
        ui.log(f"{name} ...")
    ui.display.close()
    assert "3/3 steps" in "\n".join(last_frame(screen))


def test_the_display_redraws_in_place():
    ui, screen = make()
    ui.log("One ...")
    ui.log("Two ...")
    assert re.search(r"\x1b\[\d+A", screen.getvalue())


def test_suspended_clears_the_display_and_redraws_after():
    ui, screen = make()
    ui.log("Asking ...")
    height = ui.display._height
    with ui.display.suspended():
        assert ui.display._height == 0
    assert ui.display._height == height
    assert "\x1b[?25h" in screen.getvalue()


def test_wrapped_prompts_run_with_the_display_suspended():
    ui, _ = make()
    ui.log("Asking ...")
    seen = []
    wrapped = ui.display.suspending(lambda *a: seen.append(ui.display._height) or True)
    assert wrapped("tmux") is True and seen == [0]


def test_long_lines_are_cut_to_the_terminal_width():
    ui, screen = make()
    ui.log("Wide ...")
    ui.run_command(py("print('x' * 500)"))
    assert all(len(line) < 100 for line in last_frame(screen))


def test_older_steps_are_folded_when_the_terminal_is_short():
    screen = Screen()
    ui = Lanes(Progress(stream=screen, columns=lambda: (100, 14)))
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


PLANNED = ["Checking free disk space", "Pixi install", "Rust toolchain", "Building ROS workspace", "Building lucyd",
           "Installing control panel dependencies", "Building the control panel"]


@pytest.fixture
def plan(monkeypatch):
    monkeypatch.setattr(install.sys, "platform", "linux")
    for flag in ("LUCY_BUILD_REALSENSE", "LUCY_SKIP_WARM_UP"):
        monkeypatch.delenv(flag, raising=False)
    return lambda mode="install", skip_build=False, developer=False, modules=("core",), env="full": install.planned_steps(
        mode, skip_build, developer, list(modules), env)


def test_the_planned_steps_follow_the_flags(plan):
    assert plan() == PLANNED
    assert plan(skip_build=True) == PLANNED[:2]
    assert plan(developer=True) == PLANNED[:-1]
    assert plan("build-only") == PLANNED[2:]
    assert plan("repair") == [PLANNED[0], "Removing the old builds", "Solving the packages again", *PLANNED[1:]]
    assert plan(env="local") == [PLANNED[0], "Solving the packages of the modules", *PLANNED[1:]]
    assert plan(modules=["core", "hardware"])[2] == "Firmware toolchain"


def test_the_planned_steps_hold_those_of_some_setups_only(plan, monkeypatch):
    monkeypatch.setenv("LUCY_BUILD_REALSENSE", "1")
    assert plan() == [*PLANNED, "Building librealsense"]
    monkeypatch.delenv("LUCY_BUILD_REALSENSE")
    monkeypatch.setattr(install.sys, "platform", "darwin")
    assert plan() == [*PLANNED, "Warming up the first launch"]
    monkeypatch.setenv("LUCY_SKIP_WARM_UP", "1")
    assert plan() == PLANNED


def test_the_planned_steps_are_shown_from_the_start_and_one_that_was_not_comes_before_the_next():
    ui, screen = make(planned=["Installing", "Building"])
    ui.log("Installing ...")
    assert "○ 2/2 Building" in last_frame(screen)[-1]
    ui.log("Installing tmux ...")
    ui.log("Building ...")
    assert [(step.label, step.status) for step in ui.display.steps] == [("Installing", "ok"), ("Installing tmux", "ok"), ("Building", "run")]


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
    monkeypatch.setattr(install, "INSTALL_LOG", tmp_path / "install.log")
    # main() wraps these two for the prompts; monkeypatch restores the originals afterwards.
    monkeypatch.setattr(install, "confirm_install", install.confirm_install)
    monkeypatch.setattr(install, "print_prerequisite_report", install.print_prerequisite_report)
    assert install.main(["--skip-build", "--modules", "core"]) == 0
    assert callable(seen["run_command"]) and callable(seen["log"])
    assert (tmp_path / "install.log").is_file()


def test_lucy_cli_passes_plain_to_the_install(monkeypatch):
    calls = []
    monkeypatch.setattr(lucy_cli, "install_modules", lambda *a: calls.append(list(a)) or 0)
    assert lucy_cli.main(["install", "--plain"]) == 0
    assert lucy_cli.main(["install"]) == 0
    assert calls == [["--plain"], []]


def test_no_line_of_the_display_can_wrap_the_terminal():
    """A wrapped line makes the display taller than it counts and the next redraw leaves
    its first line behind: that was the second 'Lucy' bar above the steps."""
    ui, screen = make()
    ui.log("Firmware toolchain (pixi run firmware-setup) ...")
    ui.run_command(py("print('\\t\\t\\tinfo: downloading component \\U0001F50D ' + 'rust-std ' * 30)"))
    ui.run_command(py("print('漢字' * 60)"))
    assert all(display_width(line) < 100 for line in last_frame(screen))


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
    ui = Lanes(Progress(stream=screen, columns=lambda: (100, 16)))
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
    ui, screen = make(planned=["Done", "A", "B", "Later"])
    done, a, b = ui.lane(), ui.lane(), ui.lane()
    done.log("Done ...")
    done.close(True)
    a.log("A ...")
    a.run_command(py("print('[1/2] half way')"))
    b.log("B ...")
    b.run_command(py("print('[1/4] a quarter')"))
    assert ui.display.overall() == pytest.approx((1 + 0.5 + 0.25) / 4)
    assert "1/4 steps" in last_frame(screen)[0]
    b.close(True)
    assert ui.display.overall() == pytest.approx((1 + 0.5 + 1) / 4)


def test_the_overall_bar_never_goes_past_full():
    ui, _ = make()
    for name in "ABC":
        lane = ui.lane()
        lane.log(f"{name} ...")
        lane.run_command(py("print('[9/9] done')"))
    assert ui.display.overall() <= 1.0


def test_the_planned_steps_read_dev_from_the_env_file(tmp_path, monkeypatch):
    monkeypatch.setattr(install.os, "environ", {k: v for k, v in install.os.environ.items() if k != "DEV"})
    (tmp_path / ".env").write_text("DEV=true\n")
    monkeypatch.setattr(install, "ROOT", tmp_path)
    monkeypatch.setattr(install, "run_flow", fake_flow({}))
    monkeypatch.setattr(install.Progress, "usable", staticmethod(lambda stream=None: True))
    monkeypatch.setattr(install, "INSTALL_LOG", tmp_path / "install.log")
    monkeypatch.setattr(install, "confirm_install", install.confirm_install)
    monkeypatch.setattr(install, "print_prerequisite_report", install.print_prerequisite_report)
    developers = []
    monkeypatch.setattr(install, "planned_steps", lambda mode, skip, developer, modules, env: developers.append(developer) or [])
    assert install.main(["--skip-build", "--modules", "core"]) == 0
    assert developers == [True]


def reports(printed: str) -> list[dict]:
    return [json.loads(line.removeprefix(REPORT_PREFIX)) for line in printed.splitlines() if line.startswith(REPORT_PREFIX)]


def test_the_reported_steps_hold_what_the_terminal_shows():
    screen = Screen()
    ui = Lanes(ReportedProgress(["Installing", "Building", "Later"], stream=screen))
    ui.log("Installing ...")
    ui.log("Building ...")
    ui.run_command(py("print('[1/4] a'); print('[3/4] b')"))
    assert reports(screen.getvalue())[-1] == {"steps": [
        {"label": "Installing", "status": "ok", "fraction": 1.0, "count": "", "lines": []},
        {"label": "Building", "status": "run", "fraction": 0.75, "count": "3/4", "lines": ["[1/4] a", "[3/4] b"]},
        {"label": "Later", "status": "wait", "fraction": None, "count": "", "lines": []}], "errors": []}


def test_the_log_keeps_the_output_next_to_the_reports():
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Building ...")
    ui.run_command(py("print('\\n'.join(f'\\x1b[32mline {i}\\x1b[0m' for i in range(10)))"))
    printed = [line for line in screen.getvalue().splitlines() if not line.startswith(REPORT_PREFIX)]
    assert printed == [f"line {i}" for i in range(10)]


def test_a_step_that_prints_nothing_is_reported_once():
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Waiting ...")
    ui.run_command(py("import time; time.sleep(1.5)"))
    assert len(reports(screen.getvalue())) == 1


def test_a_reported_failure_leaves_each_line_once_in_plain_text(tmp_path):
    screen = Screen()
    log = tmp_path / "install.log"
    ui = Lanes(ReportedProgress(stream=screen, log_path=log))
    ui.log("Breaking ...")
    with pytest.raises(subprocess.CalledProcessError):
        ui.run_command(py("print('a.ts:3: ERROR: boom'); print('at line 3'); raise SystemExit(3)"))
    ui.display.close()
    last = reports(screen.getvalue())[-1]
    assert last["steps"][0]["status"] == "fail" and last["errors"] == ["a.ts:3: ERROR: boom"]
    assert "\x1b" not in screen.getvalue()
    printed = [line for line in screen.getvalue().splitlines() if not line.startswith(REPORT_PREFIX)]
    assert printed == ["a.ts:3: ERROR: boom", "at line 3", f"Full log: {log}"]


def test_what_lucyd_reads_is_utf8_whatever_the_encoding_of_the_pipe():
    code = ("import sys; from progress import display_class; from lanes import Lanes; ui = Lanes(display_class()());"
            "ui.run_command([sys.executable, '-c', 'print(chr(0x27a4), \"Done with warnings\")']); ui.display.close()")
    env = {**os.environ, "LUCY_PROGRESS": "json", "PYTHONIOENCODING": "cp1252"}  # as on Windows
    done = subprocess.run(py(code), cwd=ROOT, env=env, capture_output=True)
    assert done.returncode == 0, done.stderr.decode()
    assert "\u27a4 Done with warnings" in done.stdout.decode("utf-8")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_a_second_sigterm_does_not_cut_the_end_of_the_commands_short():
    code = """import os, signal
from progress import display_class
display_class()
try:
    os.kill(os.getpid(), signal.SIGTERM)
except KeyboardInterrupt:
    os.kill(os.getpid(), signal.SIGTERM)
    print("commands ended")"""
    stopped = subprocess.run(py(code), cwd=ROOT, env={**os.environ, "LUCY_PROGRESS": "json"}, capture_output=True, text=True)
    assert stopped.stdout == "commands ended\n", stopped.stderr


def test_the_last_report_is_near_the_end_however_many_warnings_there_are():
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Building ...")
    with pytest.raises(subprocess.CalledProcessError):
        ui.run_command(py("print('\\n'.join(f'warning {i}' for i in range(300))); print('error: boom'); raise SystemExit(1)"))
    ui.display.close()
    assert "\nwarning 0\n" in screen.getvalue()
    end = "\n".join(screen.getvalue().splitlines()[-200:])  # what lucyd returns of a log
    assert [(step["label"], step["status"]) for step in reports(end)[-1]["steps"]] == [("Building", "fail")]


def test_only_the_errors_of_the_failed_step_are_reported():
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Rust ...")
    ui.run_command(py("print('warning: unused variable: `error`')"))
    ui.log("Panel ...")
    with pytest.raises(subprocess.CalledProcessError):
        ui.run_command(py("print('RequestError: getaddrinfo ENOTFOUND'); raise SystemExit(1)"))
    ui.display.close()
    assert reports(screen.getvalue())[-1]["errors"] == ["RequestError: getaddrinfo ENOTFOUND"]
    assert screen.getvalue().count("\nRequestError: getaddrinfo ENOTFOUND\n") == 1


def test_a_warning_that_names_an_error_is_not_reported_as_one():
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Building ...")
    warning = "a.cpp:12:7: warning: unused variable 'error'"
    with pytest.raises(subprocess.CalledProcessError):
        ui.run_command(py(f"print({warning!r}); print('b.cpp:3:1: error: this warning is fatal'); raise SystemExit(1)"))
    ui.display.close()
    assert reports(screen.getvalue())[-1]["errors"] == ["b.cpp:3:1: error: this warning is fatal"]
    assert f"\n{warning}\n" in screen.getvalue()


YARN_WITHOUT_NETWORK = """\
\x1b[94m\u27a4\x1b[39m YN0000: \xb7 Yarn 4.18.0
\x1b[94m\u27a4\x1b[39m \x1b[90mYN0000\x1b[39m: \u250c Resolution step
\x1b[91m\u27a4\x1b[39m YN0001: \u2502 RequestError: getaddrinfo ENOTFOUND registry.yarnpkg.com
    at ClientRequest.<anonymous> (/env/bin/yarn.js:148:14258)
    at emitErrorEvent (node:_http_client:115:11)
    at TLSSocket.socketErrorListener (node:_http_client:794:5)
\x1b[94m\u27a4\x1b[39m \x1b[90mYN0000\x1b[39m: \u2514 Completed
\x1b[91m\u27a4\x1b[39m YN0000: \xb7 Failed with errors in 0s 47ms
"""


def test_the_reason_yarn_failed_is_reported_and_not_its_summary():
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Panel ...")
    code = f"import sys; sys.stdout.buffer.write({YARN_WITHOUT_NETWORK.encode()!r}); raise SystemExit(1)"
    with pytest.raises(subprocess.CalledProcessError):
        ui.run_command(py(code))
    ui.display.close()
    assert reports(screen.getvalue())[-1]["errors"] == [
        "\u27a4 YN0001: \u2502 RequestError: getaddrinfo ENOTFOUND registry.yarnpkg.com"]


@pytest.mark.parametrize("printed, reported", [
    ("""\
CMake Error at CMakeLists.txt:9 (find_package):
  By not providing "FindFoo.cmake" in CMAKE_MODULE_PATH this project has
  asked CMake to find a package configuration file provided by "Foo".

-- Configuring incomplete, errors occurred!
""", ["CMake Error at CMakeLists.txt:9 (find_package):",
      'By not providing "FindFoo.cmake" in CMAKE_MODULE_PATH this project has',
      'asked CMake to find a package configuration file provided by "Foo".']),
    ("""\
Error:   \u00d7 failed to solve the conda requirements
  \u2570\u2500\u25b6 Cannot solve the request because of: No candidates were found for foo *.
""", ["Error:   \u00d7 failed to solve the conda requirements",
      "\u2570\u2500\u25b6 Cannot solve the request because of: No candidates were found for foo *."]),
    ("""\
CMake Error at CMakeLists.txt:9 (find_package):
  one
  two
  three
  four
  five
""", ["CMake Error at CMakeLists.txt:9 (find_package):", "one", "two", "three", "four"]),
])
def test_an_error_over_several_lines_is_reported_with_its_cause(printed, reported):
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Building ...")
    with pytest.raises(subprocess.CalledProcessError):
        ui.run_command(py(f"import sys; sys.stdout.buffer.write({printed.encode()!r}); raise SystemExit(1)"))
    ui.display.close()
    assert reports(screen.getvalue())[-1]["errors"] == reported


def test_a_crate_or_a_flag_named_after_errors_is_not_a_notice():
    screen = Screen()
    ui = Lanes(ReportedProgress(stream=screen))
    ui.log("Building ...")
    with pytest.raises(subprocess.CalledProcessError):
        ui.run_command(py("print('Compiling thiserror v2.0.12'); print('c++ -Werror -c a.cpp'); raise SystemExit(1)"))
    ui.display.close()
    assert reports(screen.getvalue())[-1]["errors"] == []
    assert "Warnings and errors:" not in screen.getvalue()
