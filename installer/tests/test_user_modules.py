"""The modules of a user in an installed Lucy: loaded, compiled into the panel, and followed by lucy dev."""

import importlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prebuilt")]
import new_module  # noqa: E402

SCRIPTS = ("user_modules", "panel_build", "running_lucy", "lucy_start", "lucy_dev", "lucy_new", "lucy_modules")
PACKAGED = {"modules": [{"id": "core", "module_type": "core", "path": "modules/core"},
                        {"id": "random", "module_type": "addon", "path": "modules/addons/random"}]}


class Installed:
    """An installed Lucy whose scripts are imported with its environment."""

    def __init__(self, folder):
        self.lucy, self.modules = folder / "share" / "lucy", folder / "modules"
        for name in ("installer", ".lucy/run", "control_panel", "modules/addons/random"):
            (self.lucy / name).mkdir(parents=True)
        self.update()

    def update(self, panel="packaged"):
        """What an update replaces."""
        (self.lucy / "installer" / "modules.json").write_text(json.dumps(PACKAGED))
        (self.lucy / ".lucy" / "installed.json").write_text(json.dumps({"modules": ["core", "random"]}))
        (self.lucy / "panel").mkdir(exist_ok=True)
        (self.lucy / "panel" / "index.html").write_text(panel)

    def catalog(self):
        return json.loads((self.lucy / "installer" / "modules.json").read_text())["modules"]

    def installed(self):
        return json.loads((self.lucy / ".lucy" / "installed.json").read_text())["modules"]

    def panel(self):
        return (self.lucy / "panel" / "index.html").read_text()

    def new(self, kind, name):
        return new_module.create(kind, name, self.modules, set())

    def build(self):
        """What lucy does before it opens the panel."""
        self.user_modules.load()
        return self.panel_build.build()

    def run(self, *units):
        """The running units, as lucyd writes them."""
        run = self.lucy / ".lucy" / "run"
        (run / "lucyd.addr").touch()
        (run / "instances.json").write_text(json.dumps([{"units": [{"name": unit} for unit in units]}]))


@pytest.fixture
def lucy(tmp_path, monkeypatch):
    installed = Installed(tmp_path)
    for name, value in {"LUCY_ROOT": installed.lucy, "LUCY_WORKSPACE": installed.lucy,
                        "LUCY_PANEL_DIR": installed.lucy / "panel", "PIXI_PROJECT_ROOT": tmp_path}.items():
        monkeypatch.setenv(name, str(value))
    for name in SCRIPTS:
        monkeypatch.delitem(sys.modules, name, raising=False)
    for name in SCRIPTS:
        setattr(installed, name, importlib.import_module(name))
    yield installed
    for name in SCRIPTS:
        sys.modules.pop(name, None)


def test_a_module_of_the_user_is_found_where_lucy_reads_its_own(lucy):
    lucy.new("robot", "my_arm")
    lucy.new("program", "my_wave")
    lucy.user_modules.load()
    assert lucy.installed() == ["core", "random", "my_wave", "my_arm"]
    arm = lucy.catalog()[-1]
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


def test_lucy_new_refuses_the_name_of_a_module_of_another_kind(lucy, monkeypatch, capsys):
    for kind, code in (("robot", 0), ("program", 1)):
        monkeypatch.setattr(sys, "argv", ["lucy new", kind, "my_arm"])
        assert lucy.lucy_new.main() == code
    assert "already has a module named my_arm" in capsys.readouterr().err
    assert lucy.catalog()[-1]["module_type"] == "robot"


@pytest.mark.parametrize("manifest, reason", [
    ("name = ", "module.toml: "), ("colour = 'red'", "a manifest holds only"),
    ("[[api.topic]]\nname = '/x'", "each [[api.topic]] has")])
def test_a_broken_module_is_left_out_with_the_reason(lucy, capsys, manifest, reason):
    lucy.new("addon", "broken").joinpath("module.toml").write_text(manifest)
    lucy.new("addon", "random")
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
    assert lucy.build() and lucy.panel() == "build 8"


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
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return Lucyctl()


RESTART = ["stop lucy.emulator@my_arm --wait", "start lucy.emulator@my_arm"]


@pytest.mark.parametrize("backend, commands", [("emulator", RESTART), ("hardware", [])])
def test_a_saved_file_never_restarts_a_real_robot(lucy, lucyctl, backend, commands):
    lucy.run(f"lucy.{backend}@my_arm")
    assert lucy.running_lucy.reload()
    lucy.running_lucy.restart_simulated_robot()
    assert lucyctl.commands() == ["reload", *commands]


def test_a_robot_starts_again_only_once_its_programs_stopped(lucy, lucyctl):
    """lucyd would keep the old manifest of a program that is still stopping."""
    lucy.run("lucy.emulator@my_arm")
    lucyctl.stopping.touch()
    lucy.running_lucy.restart_simulated_robot()
    assert lucyctl.commands() == RESTART


@pytest.mark.parametrize("refused, state, other, restarted", [
    (False, "failed", [], True), (True, "inactive", [], True),
    (False, "inactive", [], False), (False, "failed", ["lucy.emulator@other"], False)],
    ids=["failed", "refused", "stopped by the user", "another robot picked"])
def test_the_save_that_fixes_a_robot_starts_it_again(lucy, lucyctl, refused, state, other, restarted):
    lucy.run("lucy.emulator@my_arm")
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
        lucy.lucy_dev.follow_changes(stopped)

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


def test_lucy_dev_shows_the_panel_where_the_running_lucy_put_it(lucy, dev, capsys):
    lucy.lucy_start.PANEL_PORT.write_text("4999")
    dev()
    assert "shows here: http://localhost:4999" in capsys.readouterr().out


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
            assert f"shows here: http://localhost:{lucy.lucy_start.PORT}" in capsys.readouterr().out
            lucy.new("addon", "my_button")
        elif len(started) == 1:
            assert f"shows here: http://localhost:{lucy.lucy_dev.PORT}" in capsys.readouterr().out
            lucy.new("addon", "my_other")
        else:
            stopped.append(True)

    monkeypatch.setattr(lucy.lucy_dev, "start_vite", lambda interfaces: started.append(len(interfaces)) or Vite())
    monkeypatch.setattr(lucy.lucy_dev.time, "sleep", next_step)
    lucy.new("robot", "my_arm")
    lucy.lucy_dev.follow_changes(stopped)
    assert started == [1, "stopped", 2, "stopped"]


@pytest.fixture
def shared(lucy, node, tmp_path, monkeypatch):
    """The Git repository of another maker, who shares a program."""
    for name in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{name}_NAME", "maker")
        monkeypatch.setenv(f"{name}_EMAIL", "maker@example.com")
    monkeypatch.setattr(lucy.lucy_modules, "GIT", ["git"])
    monkeypatch.setenv("LUCY_YES", "1")
    repository = new_module.create("program", "my_wave", tmp_path / "maker", set()).rename(tmp_path / "My-Wave")

    def publish():
        for command in (["add", "."], ["commit", "-qm", "change"]):
            subprocess.run(["git", *command], cwd=repository, check=True)

    subprocess.run(["git", "init", "-q", repository], check=True)
    publish()
    return repository, publish


def lucy_command(lucy, monkeypatch, *words):
    monkeypatch.setattr(sys, "argv", ["lucy", *map(str, words)])
    return lucy.lucy_modules.main()


def test_a_shared_module_is_added_updated_then_removed(lucy, shared, monkeypatch):
    repository, publish = shared
    assert lucy_command(lucy, monkeypatch, "add", repository.as_uri()) == 0
    assert lucy.installed() == ["core", "random", "my_wave"]
    (repository / "program.py").write_text("faster")
    publish()
    assert lucy_command(lucy, monkeypatch, "update") == 0
    assert (lucy.modules / "addons" / "my_wave" / "program.py").read_text() == "faster"
    assert lucy_command(lucy, monkeypatch, "remove", "my_wave") == 0
    assert lucy.installed() == ["core", "random"] and not (lucy.modules / "addons" / "my_wave").exists()


def test_a_shared_robot_and_interface_land_where_lucy_reads_them(lucy, shared, monkeypatch):
    repository, publish = shared
    (repository / "config").mkdir()
    (repository / "config" / "robot_definition.yaml").touch()
    (repository / "module.toml").write_text('name = "Red Fox"')
    (repository / "panel").mkdir()
    (repository / "panel" / "index.tsx").touch()
    publish()
    assert lucy_command(lucy, monkeypatch, "add", f"{repository}/") == 0
    assert lucy.catalog()[-1]["path"] == "modules/robots/my_wave" and lucy.panel().startswith("build")


@pytest.mark.parametrize("answer, terminal, added", [("y", True, True), ("", True, False), ("y", False, False)])
def test_a_module_is_added_only_once_its_author_is_trusted(lucy, shared, monkeypatch, capsys, answer, terminal, added):
    monkeypatch.delenv("LUCY_YES")
    monkeypatch.setattr("builtins.input", lambda _: answer)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: terminal, raising=False)
    assert lucy_command(lucy, monkeypatch, "add", shared[0]) == (0 if added else 1)
    assert "can move your robot" in capsys.readouterr().out
    assert ("my_wave" in lucy.installed()) is added


def test_an_address_that_is_not_a_module_leaves_nothing_behind(lucy, shared, tmp_path, monkeypatch, capsys):
    repository, publish = shared
    (repository / "module.toml").unlink()
    publish()
    for address, reason in ((repository, "it has no module.toml"), (tmp_path / "missing", "Git failed"),
                            ("--upload-pack=x", "not the address"), ("https://example.com/random", "already has")):
        assert lucy_command(lucy, monkeypatch, "add", "--", address) == 1
        assert reason in capsys.readouterr().err
    assert not list(lucy.modules.iterdir())


@pytest.mark.parametrize("work", ["file", "commit", "module"])
def test_the_work_of_the_user_is_never_deleted(lucy, shared, monkeypatch, capsys, work):
    lucy_command(lucy, monkeypatch, "add", shared[0])
    folder = lucy.new("program", "mine") if work == "module" else lucy.modules / "addons" / "my_wave"
    (folder / "program.py").write_text("mine")
    if work == "commit":
        subprocess.run(["git", "commit", "-qam", "mine"], cwd=folder, check=True)
    assert lucy_command(lucy, monkeypatch, "remove", folder.name) == 1
    assert "only on this computer" in capsys.readouterr().err and (folder / "program.py").read_text() == "mine"


def test_a_module_git_cannot_update_stays_as_it_was(lucy, shared, monkeypatch, capsys):
    repository, _ = shared
    lucy_command(lucy, monkeypatch, "add", repository)
    repository.rename(repository.with_name("gone"))
    assert lucy_command(lucy, monkeypatch, "update") == 1
    assert "stays as it was" in capsys.readouterr().err and "my_wave" in lucy.installed()
