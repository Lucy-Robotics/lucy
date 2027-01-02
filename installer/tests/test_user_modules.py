"""The modules of a user: loaded, compiled into the panel, and followed by lucy dev."""

import importlib
import json
import os
import socket
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent / "launcher")]
import new_module  # noqa: E402
import place  # noqa: E402

SCRIPTS = ("user_modules", "running_lucy", "prebuilt.panel_build", "lucy_start", "lucy_dev")
CATALOG = {"modules": [{"id": "core", "module_type": "core", "path": "modules/core"},
                       {"id": "random", "module_type": "addon", "path": "modules/addons/random"}]}


class Installed:
    """A Lucy with its packages, whose scripts are imported as from its folder."""

    def __init__(self, folder):
        self.lucy, self.modules, self.packaged = folder / "lucy", folder / "lucy" / "modules", folder / "share" / "lucy" / "panel"
        for name in ("installer", ".lucy/run", ".lucy/packages", "control_panel", "modules/core", "modules/addons/random"):
            (self.lucy / name).mkdir(parents=True)
        for module in CATALOG["modules"]:
            (self.lucy / module["path"] / "module.toml").touch()
        self.packaged.mkdir(parents=True)
        (self.lucy / ".lucy" / "packages" / "pixi.toml").touch()
        self.update()

    def update(self, panel="packaged"):
        """What an update replaces."""
        (self.lucy / "installer" / "modules.json").write_text(json.dumps(CATALOG))
        (self.lucy / ".lucy" / "installed.json").write_text(json.dumps({"modules": ["core", "random"]}))
        (self.lucy / ".lucy" / "packages" / "commit").write_text(panel)
        (self.packaged / "index.html").write_text(panel)

    def read_installed(self):
        return json.loads((self.lucy / ".lucy" / "installed.json").read_text())

    def installed(self):
        return self.read_installed()["modules"]

    def panel(self):
        return (self.panel_build.folder() / "index.html").read_text()

    def new(self, kind, name):
        return new_module.create(kind, name, self.modules, set())

    def build(self, *changed):
        """What lucy does before it opens the panel."""
        self.user_modules.load()
        return self.panel_build.build(self.panel_build.fingerprint(changed))

    def run(self, *units):
        """The running units, as lucyd writes them."""
        run = self.lucy / ".lucy" / "run"
        (run / "instances.json").write_text(json.dumps([{"units": [{"name": unit} for unit in units]}]))


@pytest.fixture
def lucy(tmp_path, monkeypatch):
    installed = Installed(tmp_path)
    for name, value in {"ROOT": installed.lucy, "MODULES": installed.modules, "PACKAGES": installed.lucy / ".lucy" / "packages"}.items():
        monkeypatch.setattr(place, name, value)
    monkeypatch.setenv("CONDA_PREFIX", str(tmp_path))
    for name in SCRIPTS:
        monkeypatch.delitem(sys.modules, name, raising=False)
    for name in SCRIPTS:
        setattr(installed, name.rpartition(".")[2], importlib.import_module(name))
    yield installed
    for name in SCRIPTS:
        sys.modules.pop(name, None)


def test_a_module_of_the_user_is_found_where_lucy_reads_its_own(lucy):
    lucy.new("robot", "my_arm")
    lucy.new("program", "my_wave")
    lucy.user_modules.load()
    assert lucy.installed() == ["core", "random", "my_wave", "my_arm"]
    arm = lucy.read_installed()["user"][-1]
    assert (arm["name"], arm["module_type"]) == ("My Arm", "robot")
    assert (lucy.lucy / arm["path"] / "config" / "robot_definition.yaml").is_file()


def test_modules_stay_after_an_update_and_leave_when_removed(lucy):
    wave = lucy.new("program", "my_wave")
    for _ in range(2):
        lucy.user_modules.load()
        lucy.update()
    lucy.user_modules.load()
    assert lucy.installed() == ["core", "random", "my_wave"]
    wave.rename(wave.with_name("my_dance"))
    lucy.user_modules.load()
    assert lucy.installed() == ["core", "random", "my_dance"]
    assert sorted(path.name for path in (lucy.lucy / "modules" / "addons").iterdir()) == ["my_dance", "random"]
    assert (lucy.modules / "addons" / "my_dance" / "program.py").is_file()


def test_a_module_that_needs_a_renamed_one_stays(lucy):
    renamed = [{"id": name, "path": f"modules/{name}"} for name in ("mock", "teleop_hand")]
    (lucy.lucy / "installer" / "modules.json").write_text(json.dumps({"modules": CATALOG["modules"] + renamed}))
    lucy.new("addon", "my_wave").joinpath("module.toml").write_text(
        "requires = ['emulator']\n[when.emulator]\nrequires = ['teleop']")
    assert lucy.user_modules.load()
    [wave] = lucy.read_installed()["user"]
    assert (wave["requires"], wave["when"]) == (["core", "mock"], {"mock": ["teleop_hand"]})


@pytest.mark.parametrize("manifest, reason", [
    ("name = ", "module.toml: "), ("colour = 'red'", "a manifest holds only"),
    ("requires = ['gazebo']", "does not have gazebo"),
    ("[[api.topic]]\nname = '/x'", "each [[api.topic]] has"),
    ("[api.topic]\nname = '/x'\ntype = 'x/msg/Y'\naccess = 'publish'", "each [[api.topic]] is a table"),
    ("when = 1", "module.toml: "), ("requires = 1", "module.toml: ")])
def test_a_broken_module_is_left_out_with_the_reason(lucy, capsys, manifest, reason):
    lucy.new("addon", "broken").joinpath("module.toml").write_text(manifest)
    lucy.new("robot", "random")
    lucy.new("program", "my_wave")
    lucy.user_modules.load()
    errors = capsys.readouterr().err
    assert reason in errors and "broken" in errors and "already named random" in errors
    assert lucy.installed() == ["core", "random", "my_wave"]


@pytest.fixture
def node(lucy, monkeypatch):
    """Stands for pixi, yarn and npm: a build writes how many times it ran."""
    runs = []

    def run_node(*command, cwd):
        runs.append(command[:2])
        if command[0] == "npm":
            (cwd / "package-lock.json").write_text("{}")
        if command[1] == "quickbuild":
            if any("broken" in path.read_text() for path in lucy.modules.rglob("index.tsx")):
                raise lucy.panel_build.subprocess.CalledProcessError(1, command)
            (cwd / "dist").mkdir()
            (cwd / "dist" / "index.html").write_text(f"build {len(runs)}")

    monkeypatch.setattr(lucy.panel_build, "run_node", run_node)
    return runs


def test_the_panel_is_built_only_when_an_interface_changed(lucy, node):
    lucy.new("robot", "my_arm")
    assert lucy.build() and lucy.panel() == "packaged" and not node
    index = lucy.new("addon", "my_button") / "panel" / "index.tsx"
    assert lucy.build() and lucy.panel() == "build 2"
    assert lucy.build() and lucy.panel() == "build 2"
    index.write_text("changed")
    assert lucy.build() and lucy.panel() == "build 4"
    lucy.update("packaged again")
    assert lucy.build() and lucy.panel() == "build 6"
    index.unlink()
    assert lucy.build() and lucy.panel() == "packaged again" and len(node) == 6


def test_the_panel_is_built_when_a_source_of_lucy_changed(lucy, node):
    for name in ("control_panel/src/main.tsx", "modules/addons/random/panel/index.tsx", "control_panel/test/a.test.ts"):
        (lucy.lucy / name).parent.mkdir(parents=True, exist_ok=True)
        (lucy.lucy / name).write_text(name)
    assert lucy.build("control_panel/test/a.test.ts", "installer/lucy_cli.py", "control_panel/README.md") and not node
    assert lucy.build("control_panel/src/main.tsx") and lucy.panel() == "build 2"
    assert lucy.build("modules/addons/random/panel/index.tsx") and lucy.panel() == "build 4"
    assert lucy.build("control_panel/src/deleted.tsx") and lucy.panel() == "build 6"
    assert lucy.build() and lucy.panel() == "packaged"


def test_the_page_of_the_panel_lists_the_installed_modules(lucy):
    (lucy.packaged / "index.html").write_text("<html><head></head></html>")
    for modules in (["core"], ["core", "random"], ["core", "random"]):
        (lucy.lucy / ".lucy" / "installed.json").write_text(json.dumps({"modules": modules}))
        lucy.panel_build.show_installed_modules()
        assert lucy.panel() == f"<html><head><script>globalThis.LUCY_MODULES={json.dumps(modules)}</script></head></html>"


def test_an_addon_that_does_not_build_leaves_the_panel_as_it_was(lucy, node, capsys):
    index = lucy.new("addon", "my_button") / "panel" / "index.tsx"
    index.write_text("broken")
    assert not lucy.build() and lucy.panel() == "packaged"
    assert "did not build" in capsys.readouterr().err
    index.write_text("fixed")
    assert lucy.build() and lucy.panel() == "build 4"


def test_an_addon_brings_its_own_libraries(lucy, node):
    panel = lucy.new("addon", "my_button") / "panel"
    (panel / "package.json").write_text("{}")
    assert lucy.build() and ("npm", "install") in node
    built = lucy.panel()
    assert lucy.build() and lucy.panel() == built


def test_an_addon_left_out_of_a_build_is_built_once_lucy_can_read_it(lucy, node):
    manifest = lucy.new("addon", "my_button") / "module.toml"
    correct = manifest.read_text()
    manifest.write_text("name = ")
    assert lucy.build() and lucy.panel() == "packaged"
    manifest.write_text(correct)
    assert lucy.build() and lucy.panel() == "build 2"


@pytest.fixture
def lucyctl(lucy, tmp_path, monkeypatch):
    """Stands for lucyctl: the commands it got, except get, which answers with the state of the unit,
    and tree, which shows once a program that is still stopping."""
    if os.name == "nt":
        pytest.skip("a POSIX stand-in for lucyctl")

    class Lucyctl:
        called, state, refuses = tmp_path / "called", tmp_path / "state", tmp_path / "refuses"
        stopping = tmp_path / "stopping"

        def commands(self):
            commands = self.called.read_text().splitlines() if self.called.is_file() else []
            self.called.unlink(missing_ok=True)
            return commands

    path = tmp_path / "lucyctl"
    path.write_text(f'''#!/bin/sh
if [ "$1" = get ]; then echo "$2 target $(cat "{Lucyctl.state}")"; exit; fi
if [ "$1" = tree ]; then
  if [ -e "{Lucyctl.stopping}" ]; then rm "{Lucyctl.stopping}"; echo "my_wave.program@my_arm deactivating (wants)"; fi
  exit
fi
if [ "$1" = start ] && [ -e "{Lucyctl.stopping}" ]; then echo "too early:" >> "{Lucyctl.called}"; fi
echo "$@" >> "{Lucyctl.called}"
if [ "$1" = start ] && [ -e "{Lucyctl.refuses}" ]; then exit 1; fi
''')
    path.chmod(0o755)
    (tmp_path / "lucyd").symlink_to("/usr/bin/true")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return Lucyctl()


RESTART = ["stop lucy.mock@my_arm --wait", "start lucy.mock@my_arm"]


@pytest.mark.parametrize("backend, commands", [("mock", RESTART), ("hardware", [])])
def test_a_saved_file_never_restarts_a_real_robot(lucy, lucyctl, backend, commands):
    lucy.run(f"lucy.{backend}@my_arm")
    address = lucy.lucy / ".lucy" / "run" / "lucyd.addr"
    address.write_text("127.0.0.1:1")
    assert lucy.running_lucy.main("reload", "--restart") == 0 and lucyctl.commands() == []
    with socket.create_server(("127.0.0.1", 0)) as lucyd:
        address.write_text(f"127.0.0.1:{lucyd.getsockname()[1]}")
        assert lucy.running_lucy.main("reload", "--restart") == 0
    assert lucyctl.commands() == ["reload", *commands]


def test_a_robot_starts_again_only_once_its_programs_stopped(lucy, lucyctl):
    """lucyd would keep the old manifest of a program that is still stopping."""
    lucy.run("lucy.mock@my_arm")
    lucyctl.stopping.touch()
    lucy.running_lucy.restart_simulated_robot()
    assert lucyctl.commands() == RESTART


@pytest.mark.parametrize("refused, state, other, restarted", [
    (False, "failed", [], True), (True, "inactive", [], True),
    (False, "inactive", [], False), (False, "failed", ["lucy.mock@other"], False)],
    ids=["failed", "refused", "stopped by the user", "another robot picked"])
def test_the_save_that_fixes_a_robot_starts_it_again(lucy, lucyctl, refused, state, other, restarted):
    lucy.run("lucy.mock@my_arm")
    if refused:
        lucyctl.refuses.touch()
    lucy.running_lucy.restart_simulated_robot()
    assert lucyctl.commands() == RESTART
    lucyctl.refuses.unlink(missing_ok=True)
    lucyctl.state.write_text(state)
    lucy.run("core.api@my_arm", *other)
    lucy.running_lucy.restart_simulated_robot()
    assert (RESTART[1] in lucyctl.commands()) == restarted


def test_lucy_dev_follows_what_a_robot_reads(lucy):
    index = lucy.new("addon", "my_button") / "panel" / "index.tsx"
    program = lucy.new("program", "my_wave") / "program.py"
    before = lucy.lucy_dev.robot_files()
    os.utime(index, (1, 1))
    index.parents[1].joinpath(".program.py.swp").touch()
    assert lucy.lucy_dev.robot_files() == before
    os.utime(program, (1, 1))
    assert lucy.lucy_dev.robot_files() != before


def test_lucy_dev_does_not_restart_the_robot_for_a_file_its_program_writes(lucy):
    folder = lucy.new("program", "my_wave")
    unit = tomllib.loads((folder / "module.toml").read_text())["units"]["program@"]
    run = lucy.lucy / ".lucy" / "run"
    # As lucyd does: the folder of the module, unless the unit names another.
    cwd = unit.get("cwd", "%m").replace("%m", str(folder)).replace("%t", str(run)).replace("%i", "my_arm")
    Path(cwd).mkdir(parents=True, exist_ok=True)
    before = lucy.lucy_dev.robot_files()
    Path(cwd, "log.csv").write_text("1")
    assert lucy.lucy_dev.robot_files() == before


def test_a_hidden_file_in_a_subfolder_changes_nothing_for_the_robot(lucy):
    config = lucy.new("robot", "my_arm") / "config"
    os.utime(config, (1, 1))
    before = lucy.lucy_dev.robot_files()
    (config / ".robot_definition.yaml.swp").touch()
    assert lucy.lucy_dev.robot_files() == before


@pytest.fixture
def dev(lucy, monkeypatch):
    """Runs lucy dev with one step between two looks at the files, and a Vite that only runs."""
    class Vite:
        def __init__(self, *_, **__):
            pass

        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self):
            pass

    def follow(*steps):
        stopped, left = [], iter(steps)
        monkeypatch.setattr(lucy.lucy_dev.subprocess, "Popen", Vite)
        monkeypatch.setattr(lucy.lucy_dev.time, "sleep", lambda _: next(left, lambda: stopped.append(True))())
        lucy.user_modules.load()
        lucy.lucy_dev.follow_changes(stopped, 4010)

    return follow


def test_lucy_dev_installs_the_libraries_added_while_it_runs(lucy, dev, node):
    libraries = lucy.new("addon", "my_button") / "panel" / "package.json"
    npm = []

    def save():
        npm.append(node.count(("npm", "install")))
        libraries.write_text("{}")
        os.utime(libraries, (len(npm), len(npm)))

    dev(save, save, lambda: npm.append(node.count(("npm", "install"))), lambda: None)
    assert npm == [0, 1, 2] and node.count(("npm", "install")) == 2


def test_lucy_dev_goes_on_when_npm_cannot_install(lucy, dev, monkeypatch):
    libraries = lucy.new("addon", "my_button") / "panel" / "package.json"
    failed = []

    def run_node(*command, cwd):
        if command[0] == "npm":
            failed.append(cwd)
            raise lucy.panel_build.subprocess.CalledProcessError(1, [*lucy.panel_build.NODE, *command])

    monkeypatch.setattr(lucy.panel_build, "run_node", run_node)
    steps = []
    dev(lambda: libraries.write_text("{"), lambda: steps.append("after"))
    assert failed == [libraries.parent] and steps == ["after"]


def test_lucy_dev_needs_node_only_for_an_interface(lucy, monkeypatch, capsys):
    started, stopped = [], []

    class Vite:
        def poll(self):
            return None

        def terminate(self):
            started.append("stopped")

        def wait(self):
            pass

    def next_step(_):
        if not started:
            assert "shows here: http://localhost:4010" in capsys.readouterr().out
            lucy.new("addon", "my_button")
        elif len(started) == 1:
            assert f"shows here: http://localhost:{lucy.lucy_dev.PORT}" in capsys.readouterr().out
            lucy.new("addon", "my_other")
        else:
            stopped.append(True)

    monkeypatch.setattr(lucy.lucy_dev, "start_vite", lambda interfaces: started.append(len(interfaces)) or Vite())
    monkeypatch.setattr(lucy.lucy_dev.time, "sleep", next_step)
    lucy.new("robot", "my_arm")
    lucy.lucy_dev.follow_changes(stopped, 4010)
    assert started == [1, "stopped", 2, "stopped"]
