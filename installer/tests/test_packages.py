"""Lucy with its packages: only what has none, or what changed since, is compiled."""

import json
import shutil
import subprocess
import sys

import pytest
from lucy_folder import WORKSPACE, Lucy, git

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for pixi and colcon")
CAMERA = "modules/addons/camera/camera/node.py"


@pytest.fixture
def lucy(tmp_path):
    return Lucy(tmp_path, has_packages=True)


def default_features(lucy):
    line = next(line for line in (lucy.packages / "pixi.toml").read_text().splitlines() if line.startswith("default"))
    return json.loads(line.partition("features = ")[2].partition(", solve")[0] or "[]")


def is_current(lucy):
    code = "import sys; sys.path.insert(0, 'installer'); import packages; print(packages.is_current())"
    return subprocess.run([sys.executable, "-c", code], cwd=lucy.root, env=lucy.env, capture_output=True, text=True).stdout.strip() == "True"


def test_a_module_with_a_package_is_only_downloaded(lucy):
    added = lucy("add", "camera")
    assert added.returncode == 0, added.stderr
    assert lucy.built() == [] and default_features(lucy) == ["camera"]
    assert lucy.installed()["modules"] == ["core", "random", "camera"]
    assert lucy("remove", "camera").returncode == 0 and default_features(lucy) == []


def test_a_module_of_the_user_does_not_make_the_others_compile(lucy):
    assert lucy("new", "program", "my_wave").returncode == 0
    assert lucy("add", "camera").returncode == 0 and lucy.built() == []


def test_a_module_without_a_package_is_compiled_until_it_is_removed(lucy):
    assert lucy("add", "gazebo").returncode == 0
    assert lucy.built() == ["lucy_gazebo"] and default_features(lucy) == ["gazebo", "build"]
    assert lucy("remove", "gazebo").returncode == 0
    assert lucy.built() == [] and default_features(lucy) == [] and not (lucy.root / "install").exists()


def test_only_the_module_that_changed_is_compiled(lucy):
    lucy("add", "camera")
    assert is_current(lucy)
    (lucy.root / CAMERA).write_text("mine")
    (lucy.root / "modules" / "addons" / "random" / "module.toml").write_text("")
    (lucy.root / "installer" / "place.py").open("a").write("\n")
    assert not is_current(lucy)
    assert lucy("build").returncode == 0 and lucy.built() == ["lucy_camera"] and is_current(lucy)
    git(lucy.root, "add", ".")
    git(lucy.root, "commit", "-qm", "mine")
    assert is_current(lucy)
    (lucy.root / CAMERA).write_text("mine again")
    assert not is_current(lucy)
    (lucy.root / CAMERA).unlink()
    assert lucy("build").returncode == 0 and lucy.built() == [] and not (lucy.root / "install" / "lucy_camera").exists()


def test_a_change_of_a_module_that_is_not_installed_compiles_nothing(lucy):
    (lucy.root / CAMERA).write_text("mine")
    assert lucy("build").returncode == 0 and lucy.built() == []


@pytest.mark.parametrize("name", ["pixi.toml", "modules/core/msgs/Pose.msg"])
def test_what_every_module_depends_on_asks_to_compile_all_of_lucy(lucy, name):
    (lucy.root / name).write_text("changed")
    built = lucy("build")
    assert built.returncode == 1 and f"{name} changed" in built.stderr and "python3 install.py" in built.stderr
    assert lucy.built() == []


def test_the_firmware_of_a_board_is_compiled_only_when_it_is_picked(lucy):
    catalog = json.loads((lucy.root / "installer" / "modules.json").read_text())
    next(m for m in catalog["modules"] if m["id"] == "gazebo")["requires"].append("board")
    (lucy.root / "installer" / "modules.json").write_text(json.dumps(catalog))
    assert lucy("add", "gazebo").returncode == 0 and lucy.built() == ["lucy_gazebo"]
    assert lucy("add", "board").returncode == 0 and lucy.built() == ["lucy_board lucy_gazebo"]


def test_without_internet_lucy_stays_as_it_was(lucy):
    (lucy.packages / "offline").touch()
    assert lucy("add", "camera").returncode == 1
    assert (lucy.packages / "pixi.toml").read_text() == WORKSPACE and lucy.installed()["modules"] == ["core", "random"]


def test_a_module_that_did_not_compile_is_compiled_when_it_is_added_again(lucy):
    colcon = lucy.bin / "colcon"
    works = colcon.read_text()
    colcon.write_text("#!/bin/sh\nexit 1\n")
    assert lucy("add", "gazebo").returncode == 1
    colcon.write_text(works)
    assert lucy("add", "gazebo").returncode == 0 and lucy.built() == ["lucy_gazebo"]
    assert "nothing to do" in lucy("add", "gazebo").stdout and lucy.built() == []


def test_a_stopped_change_leaves_lucy_as_it_was(lucy):
    assert lucy("add", "camera").returncode == 0
    before = (lucy.packages / "pixi.toml").read_text()
    lucy.env["LUCY_PROGRESS"] = "json"  # as lucyd, which stops it with SIGTERM
    (lucy.packages / "stopped").touch()
    stopped = lucy("remove", "camera")
    assert stopped.returncode != 0 and steps_of(stopped.stdout) == [("Installing packages", "cancel")]
    assert (lucy.packages / "pixi.toml").read_text() == before and "camera" in lucy.installed()["modules"]


def test_what_is_already_installed_is_not_downloaded_again(lucy):
    (lucy.packages / "offline").touch()
    assert lucy("install").returncode == 0


@pytest.fixture
def release(lucy):
    return lucy.publish()


def test_an_update_goes_to_the_release_and_keeps_the_modules_and_the_changes(lucy, release):
    lucy("add", "camera")
    (lucy.root / "modules" / "core" / "tools" / "mine.py").write_text("mine")
    updated = lucy("update")
    assert updated.returncode == 0, updated.stderr
    assert (lucy.root / CAMERA).read_text() == "released" and (lucy.packages / "pixi.lock").read_text() == "next"
    assert lucy.installed()["modules"] == ["core", "random", "camera"] and default_features(lucy) == ["camera", "build"]
    assert lucy.built() == ["lucy_tools"]


@pytest.mark.parametrize("problem", ["no internet", "own changes", "own commit"])
def test_an_update_that_fails_changes_nothing(lucy, release, problem):
    if problem == "no internet":
        shutil.rmtree(release)
    else:
        (lucy.root / CAMERA).write_text("mine")
    if problem == "own commit":
        git(lucy.root, "add", ".")
        git(lucy.root, "commit", "-qm", "mine")
    head = git(lucy.root, "rev-parse", "HEAD")
    updated = lucy("update")
    assert updated.returncode == 1 and "stays as it was" in updated.stderr
    assert git(lucy.root, "rev-parse", "HEAD") == head and (lucy.packages / "pixi.lock").read_text() == ""


def last_report(printed):
    last = [line for line in printed.splitlines() if line.startswith("progress: ")][-1]
    return json.loads(last.removeprefix("progress: "))["steps"]


def steps_of(printed):
    """The label and the end of each step, as the panel gets them."""
    return [(step["label"], step["status"]) for step in last_report(printed)]


def test_the_panel_is_told_the_steps_of_a_change(lucy):
    assert "progress: " not in lucy("add", "camera").stdout
    lucy.env["LUCY_PROGRESS"] = "json"
    assert steps_of(lucy("remove", "camera").stdout) == [("Installing packages", "ok")]
    assert steps_of(lucy("add", "gazebo").stdout) == [("Installing packages", "ok"), ("Building ROS packages", "ok")]
    (lucy.packages / "offline").touch()
    failed = lucy("add", "camera")
    assert failed.returncode == 1 and steps_of(failed.stdout) == [("Installing packages", "fail"), ("Building ROS packages", "wait")]
    log = lucy.root / ".lucy" / "install.log"
    assert f"Full log: {log.resolve()}" in failed.stdout and "$ pixi workspace" in log.read_text()


@pytest.mark.parametrize("changed, step", [("apps/lucyd/main.rs", "Building lucyd"),
                                           ("control_panel/src/main.tsx", "Building the control panel")])
def test_the_count_of_the_ros_packages_does_not_fill_the_bar_of_the_next_build(lucy, changed, step):
    (lucy.bin / "cargo").write_text("#!/bin/sh\nexit 1\n")  # The stand-in for yarn fails too: the last report is in that build.
    (lucy.bin / "cargo").chmod(0o755)
    for name in (CAMERA, changed):
        (lucy.root / name).parent.mkdir(parents=True, exist_ok=True)
        (lucy.root / name).write_text("mine")
    lucy.env["LUCY_PROGRESS"] = "json"
    printed = lucy("add", "camera").stdout
    assert lucy.built() == ["lucy_camera"]
    assert last_report(printed)[-1]["fraction"] is None
    assert steps_of(printed) == [("Installing packages", "ok"), ("Building ROS packages", "ok"), (step, "fail")]


@pytest.mark.parametrize("stop, status", [("raise KeyboardInterrupt", "cancel"), ("run(['no-such-command'])", "fail")])
def test_a_step_that_stops_is_not_reported_as_done(lucy, stop, status):
    code = ("import sys; sys.path.insert(0, 'installer'); import packages\n"
            f"with packages.steps([]) as (log, run):\n    log('Installing ...')\n    {stop}")
    stopped = subprocess.run([sys.executable, "-c", code], cwd=lucy.root, env={**lucy.env, "LUCY_PROGRESS": "json"},
                             capture_output=True, text=True)
    assert steps_of(stopped.stdout) == [("Installing", status)]
