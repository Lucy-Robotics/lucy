"""Tests for the task graph (installer/tasks.py) and the install flow built on it."""

import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

import install  # noqa: E402
from tasks import Task, TaskGraphError, order, run_graph  # noqa: E402

WAIT = 10  # seconds a test waits for another thread before deciding it will never come


def recorder(log, name):
    return lambda: log.append(name)


def test_order_respects_needs_and_the_declaration_order_breaks_ties():
    tasks = [
        Task("late", lambda: None, needs=("root",)),
        Task("root", lambda: None),
        Task("other", lambda: None),
        Task("leaf", lambda: None, needs=("late", "other")),
    ]
    # `late` is declared first but needs `root`; `other` is ready from the start and goes before it.
    assert order(tasks) == ["root", "late", "other", "leaf"]


def test_a_sequential_run_follows_the_declaration_order():
    ran = []
    names = ["a", "b", "c", "d", "e"]
    tasks = [Task(n, recorder(ran, n), needs=tuple(names[max(0, i - 1):i])) for i, n in enumerate(names)]
    results = run_graph(tasks)
    assert ran == names and list(results) == names


def test_results_are_returned_by_name():
    assert run_graph([Task("a", lambda: 1), Task("b", lambda: 2, needs=("a",))]) == {"a": 1, "b": 2}


def test_a_cycle_is_an_error_that_names_the_tasks():
    tasks = [Task("a", lambda: None, needs=("b",)), Task("b", lambda: None, needs=("a",)), Task("c", lambda: None)]
    with pytest.raises(TaskGraphError, match="Cycle.*a, b") as caught:
        run_graph(tasks)
    assert "c" not in str(caught.value).split(":")[1]
    assert isinstance(caught.value, ValueError)  # install.py's main() prints it as a failed install


def test_an_unknown_need_and_a_duplicate_name_are_errors():
    with pytest.raises(TaskGraphError, match="'a' needs 'ghost'"):
        order([Task("a", lambda: None, needs=("ghost",))])
    with pytest.raises(TaskGraphError, match="Duplicate task name: a"):
        order([Task("a", lambda: None), Task("a", lambda: None)])


@pytest.mark.parametrize("jobs", [1, 3])
def test_a_task_whose_when_is_false_is_skipped_and_its_dependents_still_run(jobs):
    ran = []
    tasks = [
        Task("a", recorder(ran, "a")),
        Task("b", recorder(ran, "b"), needs=("a",), when=lambda: False),
        Task("c", recorder(ran, "c"), needs=("b",)),
    ]
    results = run_graph(tasks, jobs=jobs)
    assert ran == ["a", "c"] and "b" not in results


def test_a_sequential_error_propagates_as_it_is_and_stops_the_run():
    ran = []

    def boom():
        raise subprocess.CalledProcessError(3, ["x"])

    tasks = [Task("a", boom), Task("b", recorder(ran, "b"), needs=("a",))]
    with pytest.raises(subprocess.CalledProcessError):
        run_graph(tasks)
    assert ran == []


def test_two_independent_tasks_overlap():
    left, right = threading.Event(), threading.Event()
    seen = {}

    def one():
        left.set()
        seen["one"] = right.wait(WAIT)

    def two():
        right.set()
        seen["two"] = left.wait(WAIT)

    run_graph([Task("one", one), Task("two", two)], jobs=2)
    assert seen == {"one": True, "two": True}


def test_a_task_waits_for_everything_it_needs():
    ran = []
    gate = threading.Event()

    def slow():
        gate.wait(WAIT)
        ran.append("slow")

    def fast():
        ran.append("fast")
        gate.set()

    tasks = [Task("slow", slow), Task("fast", fast), Task("join", recorder(ran, "join"), needs=("slow", "fast"))]
    run_graph(tasks, jobs=2)
    assert ran == ["fast", "slow", "join"]


def test_a_failure_cancels_the_others_and_raises_the_original_exception():
    started, killed = threading.Event(), threading.Event()
    ran = []

    def long():
        started.set()
        if not killed.wait(WAIT):  # the cancel is what ends it
            raise AssertionError("never cancelled")
        raise RuntimeError("killed")  # what a killed command raises: it must not be the one reported

    def boom():
        assert started.wait(WAIT)
        raise subprocess.CalledProcessError(7, ["cmd"])

    tasks = [Task("long", long), Task("boom", boom), Task("after", recorder(ran, "after"), needs=("boom",))]
    with pytest.raises(subprocess.CalledProcessError) as caught:
        run_graph(tasks, jobs=2, cancel=killed.set)
    assert caught.value.returncode == 7 and ran == []


def test_keyboard_interrupt_cancels_and_is_raised():
    cancelled = []
    gate = threading.Event()

    def interrupted():
        raise KeyboardInterrupt

    def other():
        gate.wait(WAIT)

    def cancel():
        cancelled.append(True)
        gate.set()

    with pytest.raises(KeyboardInterrupt):
        run_graph([Task("a", interrupted), Task("b", other)], jobs=2, cancel=cancel)
    assert cancelled == [True]


def test_an_interactive_task_runs_alone():
    lock = threading.Lock()
    active, overlaps, ran = [0], [], []

    def tracked(name, interactive):
        def run():
            with lock:
                active[0] += 1
                if interactive and active[0] != 1:
                    overlaps.append(f"{name} started beside another task")
            threading.Event().wait(0.05)  # long enough for a wrongly started task to show up
            with lock:
                if interactive and active[0] != 1:
                    overlaps.append(f"another task started during {name}")
                active[0] -= 1
                ran.append(name)
        return run

    tasks = [
        Task("a", tracked("a", False)),
        Task("ask", tracked("ask", True), interactive=True),
        Task("b", tracked("b", False)),
        Task("c", tracked("c", False)),
    ]
    run_graph(tasks, jobs=3)
    assert overlaps == []
    # Ready from the start and declared before b and c: nothing declared later starts ahead of it.
    assert ran.index("ask") < min(ran.index("b"), ran.index("c"))


# --- the install flow ----------------------------------------------------------------------


HISTORICAL_ORDER = [
    "require_disk_space", "require_real_python", "ensure_pixi", "ensure_tmux", "ensure_egl_driver",
    "ensure_msvc", "require_prerequisites", "pixi_install", "ensure_macos_linker",
    "setup_firmware_toolchain", "pixi ros-build", "pixi lucyd-build", "pixi panel-install", "pixi panel-build",
    "build_local_realsense_optional", "warm_up_macos_first_launch", "install_lucy_command",
    "turn_on_completion",
]


def patch_flow(monkeypatch, calls, tmp_path, pixi_run=None):
    def note(name, result=None):
        def function(*args, **kwargs):
            calls.append(name)
            return result
        return function

    for name in ("require_disk_space", "require_real_python", "ensure_pixi", "ensure_msvc",
                 "require_prerequisites", "pixi_install", "ensure_macos_linker", "setup_firmware_toolchain",
                 "build_local_realsense_optional", "warm_up_macos_first_launch", "install_lucy_command",
                 "remove_build_artifacts"):
        monkeypatch.setattr(install, name, note(name))
    monkeypatch.setattr(install.shell_startup, "turn_on_completion", note("turn_on_completion"))
    monkeypatch.setattr(install, "ensure_tmux", note("ensure_tmux", "tmux warning"))
    monkeypatch.setattr(install, "ensure_egl_driver", note("ensure_egl_driver"))
    monkeypatch.setattr(install, "install_lucy_command", note("install_lucy_command", "path warning"))
    monkeypatch.setattr(install, "drop_system_ros", lambda: [])
    monkeypatch.setattr(install, "system_ros_notice", lambda dropped: None)
    monkeypatch.setattr(install, "load_dotenv", lambda root: {})
    monkeypatch.setattr(install, "is_nix_environment", lambda: False)
    monkeypatch.setattr(install, "pixi_run", pixi_run or (lambda root, args, rc, env="full": calls.append("pixi " + args[-1])))
    monkeypatch.setenv("LUCY_SKIP_FIRMWARE_SETUP", "")
    monkeypatch.delenv("COLCON_DEFAULTS_FILE", raising=False)
    monkeypatch.delenv("LUCY_COLCON_DEFAULTS_WRITTEN", raising=False)
    (tmp_path / "pixi.lock").write_text("")


def test_the_flow_runs_the_steps_in_the_historical_order(monkeypatch, tmp_path):
    calls = []
    patch_flow(monkeypatch, calls, tmp_path)
    summary = install.run_flow(tmp_path, "install", developer=False, modules=["core", "hardware"],
                               run_command=lambda *a, **k: 0, log=lambda m: None)
    assert calls == HISTORICAL_ORDER
    assert summary["warnings"] == ["tmux warning", "path warning"]


@pytest.mark.parametrize("mode, developer", [("install", False), ("repair", True), ("build-only", False)])
def test_the_flow_opens_the_planned_steps(monkeypatch, tmp_path, mode, developer):
    patch_flow(monkeypatch, [], tmp_path)
    lines = []
    install.run_flow(tmp_path, mode, developer=developer, modules=["core"], run_command=lambda *a, **k: 0, log=lines.append)
    assert [line.removesuffix(" ...") for line in lines if line.endswith(" ...")] == install.planned_steps(
        mode, False, developer, ["core"], "full")


def test_developer_mode_has_no_production_panel_build(monkeypatch, tmp_path):
    calls = []
    patch_flow(monkeypatch, calls, tmp_path)
    install.run_flow(tmp_path, "install", developer=True, modules=["core"], run_command=lambda *a, **k: 0,
                     log=lambda m: None)
    assert "pixi panel-build" not in calls and "setup_firmware_toolchain" not in calls
    assert "pixi panel-install" in calls


def test_skip_build_stops_after_pixi_install(monkeypatch, tmp_path):
    calls = []
    patch_flow(monkeypatch, calls, tmp_path)
    install.run_flow(tmp_path, "install", skip_build=True, modules=["core"], run_command=lambda *a, **k: 0,
                     log=lambda m: None)
    assert calls[-1] == "pixi_install" and "ensure_msvc" not in calls


def test_repair_cleans_and_re_locks_before_pixi_install(monkeypatch, tmp_path):
    calls = []
    patch_flow(monkeypatch, calls, tmp_path)
    install.run_flow(tmp_path, "repair", modules=["core"], run_command=lambda *a, **k: 0, log=lambda m: None)
    assert calls[calls.index("require_prerequisites") + 1:calls.index("pixi_install")] == [
        "remove_build_artifacts", "pixi lock"]


def test_a_failing_step_raises_the_same_error_as_before(monkeypatch, tmp_path):
    calls = []
    patch_flow(monkeypatch, calls, tmp_path)

    def broken(root, args, rc, env="full"):
        raise subprocess.CalledProcessError(2, ["pixi", *args])

    monkeypatch.setattr(install, "pixi_run", broken)
    with pytest.raises(subprocess.CalledProcessError):
        install.run_flow(tmp_path, "install", modules=["core"], run_command=lambda *a, **k: 0, log=lambda m: None)
    assert "build_local_realsense_optional" not in calls


def fake_lane():
    return SimpleNamespace(log=lambda m: None, run_command=lambda *a, **k: 0, close=lambda ok: None)


def test_the_panel_and_the_ros_build_run_together_with_jobs(monkeypatch, tmp_path):
    ros, panel = threading.Event(), threading.Event()
    seen = {}
    calls = []

    def pixi_run(root, args, rc, env="full"):
        if args[-1] == "ros-build":
            ros.set()
            seen["ros"] = panel.wait(WAIT)
        elif args[-1] == "panel-install":
            panel.set()
            seen["panel"] = ros.wait(WAIT)

    patch_flow(monkeypatch, calls, tmp_path, pixi_run)
    install.run_flow(tmp_path, "install", developer=True, modules=["core"], io=fake_lane, jobs=2,
                     run_command=lambda *a, **k: 0, log=lambda m: None)
    assert seen == {"ros": True, "panel": True}


def test_a_failure_in_one_branch_cancels_the_other(monkeypatch, tmp_path):
    cancelled = threading.Event()
    calls = []

    def pixi_run(root, args, rc, env="full"):
        if args[-1] == "ros-build":
            raise subprocess.CalledProcessError(9, ["pixi", *args])
        if args[-1] == "panel-install":
            assert cancelled.wait(WAIT)  # a yarn still running: only the cancel ends it

    patch_flow(monkeypatch, calls, tmp_path, pixi_run)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        install.run_flow(tmp_path, "install", developer=True, modules=["core"], io=fake_lane, jobs=2,
                         cancel=cancelled.set, run_command=lambda *a, **k: 0, log=lambda m: None)
    assert caught.value.returncode == 9
    assert "build_local_realsense_optional" not in calls


def test_the_colcon_environment_is_set_before_any_build_task_starts(monkeypatch, tmp_path):
    calls, seen = [], {}

    def pixi_run(root, args, rc, env="full"):
        seen[args[-1]] = install.os.environ.get("COLCON_DEFAULTS_FILE")

    patch_flow(monkeypatch, calls, tmp_path, pixi_run)
    install.run_flow(tmp_path, "install", developer=False, modules=["core"], io=fake_lane, jobs=2,
                     run_command=lambda *a, **k: 0, log=lambda m: None)
    install.os.environ.pop("COLCON_DEFAULTS_FILE", None)
    install.os.environ.pop("LUCY_COLCON_DEFAULTS_WRITTEN", None)
    assert all(seen[task] for task in ("ros-build", "panel-install", "panel-build"))


def test_without_a_display_the_flow_stays_sequential_whatever_jobs_says(monkeypatch, tmp_path):
    calls = []
    patch_flow(monkeypatch, calls, tmp_path)
    install.run_flow(tmp_path, "install", modules=["core", "hardware"], jobs=4,
                     run_command=lambda *a, **k: 0, log=lambda m: None)
    assert calls == HISTORICAL_ORDER


def test_lucy_jobs_one_forces_the_sequential_mode():
    assert install.parallel_jobs({"LUCY_JOBS": "1"}) == 1
    assert install.parallel_jobs({"LUCY_JOBS": "3"}) == 3
    assert install.parallel_jobs({}) == install.DEFAULT_JOBS
    assert install.parallel_jobs({"LUCY_JOBS": "many"}) == install.DEFAULT_JOBS
    assert install.parallel_jobs({"LUCY_JOBS": "0"}) == install.DEFAULT_JOBS
