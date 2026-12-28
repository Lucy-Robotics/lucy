"""The same lucy command runs in a clone and in the prebuilt Lucy: each test runs in both."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(INSTALLER), str(INSTALLER / "prebuilt")]
import build_workspace  # noqa: E402
import module_commands  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-in for pixi")

PIXI = f"""#!{sys.executable}
import os, sys
words = sys.argv[1:]
if words[0] == "exec":
    os.execvp("git", words[3:])
if words[0] in ("workspace", "install"):
    import json, pathlib, re
    manifest = pathlib.Path(words[words.index("--manifest-path") + 1])
    text = manifest.read_text()
    if words[0] == "workspace":
        picks = json.dumps([words[i + 1] for i, word in enumerate(words) if word == "--feature"])
        manifest.write_text(re.sub("^default = .*", f'default = {{{{ features = {{picks}}, solve-group = "lucy" }}}}', text, flags=re.M))
        sys.exit()
    module = manifest.parent / "share/lucy/modules/backends/gazebo/module.toml"
    if (manifest.parent / "offline").exists():
        sys.exit(1)
    module.touch() if 'default = {{ features = ["gazebo"]' in text else module.unlink(missing_ok=True)
    sys.exit()
os.execv(sys.executable, words[words.index("python"):])
"""
CATALOG = {"modules": [
    {"id": name, "name": name, "description": "", "module_type": kind, "requires": [] if name == "core" else ["core"],
     "packages": [], "pixi_feature": False, "path": path}
    for name, kind, path in (("core", "core", "modules/core"), ("random", "addon", "modules/addons/random"),
                             ("gazebo", "backend", "modules/backends/gazebo"))],
    "environments": [{"name": "minimal", "features": []}, {"name": "full", "features": []}],
    "profiles": {"default": ["random"]}}


class Lucy:
    def __init__(self, folder, is_clone):
        self.root = folder / "clone" if is_clone else folder / "home" / "share" / "lucy"
        self.modules = self.root / "modules" if is_clone else folder / "home" / "modules"
        self.is_clone, self.builds = is_clone, self.root / "builds"
        build_workspace.install_commands(self.root)
        for module in CATALOG["modules"]:
            manifest = self.root / module["path"] / "module.toml"
            manifest.parent.mkdir(parents=True)
            if is_clone or module["id"] != "gazebo":
                manifest.touch()
        if not is_clone:
            (self.root / "panel").mkdir()
            (self.root / "control_panel").mkdir()
            for page in ("panel", "control_panel"):
                (self.root / page / "index.html").write_text("<head></head>")
            (folder / "home" / "pixi.lock").touch()
            (folder / "home" / "pixi.toml").write_text(
                '[environments]\ndefault = { solve-group = "lucy" }\nmodules = { features = ["gazebo"], solve-group = "lucy" }\n')
        (self.root / ".lucy").mkdir()
        (self.root / "installer" / "modules.json").write_text(json.dumps(CATALOG))
        (self.root / ".lucy" / "installed.json").write_text(json.dumps({"modules": ["core", "random"], "environment": "minimal"}))
        if is_clone:
            shutil.copytree(INSTALLER.parent / "launcher", self.root / "launcher", dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
            (self.root / "pixi.toml").touch()
            (self.root / "install.py").write_text(
                f"import pathlib, sys\npathlib.Path({str(self.builds)!r}).open('a').write(' '.join(sys.argv[1:]) + '\\n')\n")
        pixi = folder / "bin" / "pixi"
        pixi.parent.mkdir()
        pixi.write_text(PIXI)
        pixi.chmod(0o755)
        maker = {f"GIT_{who}_{what}": "maker@example.com" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
        self.env = {**os.environ, **maker, "HOME": str(folder), "LUCY_YES": "1", "PIXI_PROJECT_ROOT": str(folder / "home"),
                    "PATH": f"{pixi.parent}{os.pathsep}{os.environ['PATH']}"}

    def __call__(self, *words):
        return subprocess.run([sys.executable, str(self.root / "installer" / "lucy_cli.py"), *map(str, words)],
                              env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    def installed(self):
        return json.loads((self.root / ".lucy" / "installed.json").read_text())

    def git(self, *command, cwd):
        subprocess.run(["git", *command], cwd=cwd, env=self.env, check=True, capture_output=True)


@pytest.fixture(params=["clone", "prebuilt"])
def lucy(request, tmp_path):
    return Lucy(tmp_path, request.param == "clone")


@pytest.fixture
def shared(lucy, tmp_path):
    """The Git repository of another maker."""
    repository = tmp_path / "maker" / "My-Wave"
    shutil.copytree(INSTALLER / "examples" / "program", repository, ignore=shutil.ignore_patterns("__pycache__"))
    lucy.git("init", "-q", cwd=repository)

    def publish():
        lucy.git("add", ".", cwd=repository)
        lucy.git("commit", "-qm", "change", cwd=repository)

    publish()
    return repository, publish


def test_a_shared_module_is_added_by_its_address_updated_then_removed(lucy, shared):
    repository, publish = shared
    catalog = (lucy.root / "installer" / "modules.json").read_bytes()
    added = lucy("add", repository.as_uri())
    assert added.returncode == 0, added.stderr
    assert "can move your robot" in added.stdout
    assert lucy.installed()["modules"] == ["core", "random", "my_wave"]
    assert [m["path"] for m in lucy.installed()["user"]] == ["modules/addons/my_wave"]
    assert (lucy.root / "modules" / "addons" / "my_wave" / "program.py").is_file()
    assert "[x] my_wave" in lucy("list", "addons").stdout
    (repository / "program.py").write_text("faster")
    publish()
    assert lucy("update").returncode == 0
    assert (lucy.modules / "addons" / "my_wave" / "program.py").read_text() == "faster"
    assert lucy("remove", "my_wave").returncode == 0
    assert lucy.installed()["modules"] == ["core", "random"] and not (lucy.modules / "addons" / "my_wave").exists()
    # A pull of the clone never meets a file `lucy add` changed.
    assert (lucy.root / "installer" / "modules.json").read_bytes() == catalog


def test_a_module_of_your_own_is_there_as_soon_as_it_is_written(lucy):
    created = lucy("new", "robot", "my_arm")
    assert created.returncode == 0, created.stderr
    assert str(lucy.modules / "robots" / "my_arm") in created.stdout and "lucy dev" in created.stdout
    assert lucy.installed()["modules"][-1] == "my_arm" and not lucy.builds.exists()
    refused = lucy("remove", "my_arm")
    assert refused.returncode == 1 and "only on this computer" in refused.stderr
    assert lucy("new", "addon", "random").returncode == 1


def test_a_module_that_needs_one_of_the_catalog(lucy, shared):
    repository, publish = shared
    manifest = repository / "module.toml"
    manifest.write_text('requires = ["gazebo"]\n' + manifest.read_text())
    publish()
    added = lucy("add", repository)
    if lucy.is_clone:
        assert lucy.builds.read_text() == "\n" and lucy.installed()["modules"][-1] == "my_wave"
    else:
        assert "does not have gazebo" in added.stderr and "my_wave" not in lucy.installed()["modules"]


def test_only_a_clone_builds_ros_code(lucy, shared):
    repository, publish = shared
    (repository / "package.xml").write_text("<package><name>my_wave</name></package>")
    publish()
    assert lucy("add", repository).returncode == 0
    assert lucy.builds.exists() == lucy.is_clone


def test_a_module_of_the_catalog_is_added_by_its_name(lucy):
    added = lucy("add", "gazebo")
    assert added.returncode == 0, added.stderr
    if lucy.is_clone:
        assert lucy.builds.read_text() == "--modules core,random,gazebo\n"
    else:  # Downloaded, not built.
        assert lucy.installed()["modules"] == ["core", "random", "gazebo"]
        assert lucy("remove", "gazebo").returncode == 0 and lucy.installed()["modules"] == ["core", "random"]
    assert "unknown module(s) nope" in lucy("add", "nope").stderr


@pytest.mark.parametrize("lucy", ["prebuilt"], indirect=True)
def test_the_prebuilt_lucy_stays_as_it_was_when_a_module_cannot_be_added(lucy):
    manifest = lucy.modules.parent / "pixi.toml"
    before = manifest.read_text()
    (lucy.modules.parent / "offline").touch()
    assert lucy("add", "gazebo").returncode == 1 and manifest.read_text() == before
    assert "one block" in lucy("add", "random").stderr and "one block" in lucy("remove", "random").stderr
    manifest.write_text(before.replace('["gazebo"]', "[]"))
    refused = lucy("add", "gazebo")
    assert refused.returncode == 2 and "lucy install --dev" in refused.stderr


def test_a_shared_robot_lands_beside_the_robots(lucy, shared):
    repository, publish = shared
    (repository / "config").mkdir()
    (repository / "config" / "robot_definition.yaml").touch()
    (repository / "module.toml").write_text('name = "Red Fox"')
    publish()
    assert lucy("add", f"{repository}/").returncode == 0
    robot = lucy.installed()["user"][0]
    assert (robot["path"], robot["name"]) == ("modules/robots/my_wave", "Red Fox")


@pytest.mark.parametrize("answer, terminal, trusted", [("y", True, True), ("", True, False), ("y", False, False)])
def test_a_module_is_added_only_once_its_author_is_trusted(monkeypatch, answer, terminal, trusted):
    monkeypatch.delenv("LUCY_YES", raising=False)
    monkeypatch.setattr("builtins.input", lambda _: answer)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: terminal, raising=False)
    assert module_commands.trusts("my_wave") is trusted


def test_the_modules_added_before_a_wrong_address_are_used(lucy, shared, tmp_path):
    assert lucy("add", shared[0], tmp_path / "missing/").returncode == 1
    assert "my_wave" in lucy.installed()["modules"]


def test_a_script_adds_nothing_without_an_answer(lucy, shared):
    del lucy.env["LUCY_YES"]
    refused = lucy("add", shared[0])
    assert refused.returncode == 1 and "LUCY_YES=1" in refused.stderr
    assert lucy.installed()["modules"] == ["core", "random"]


def test_an_address_that_is_not_a_module_leaves_nothing_behind(lucy, shared, tmp_path):
    repository, publish = shared
    (repository / "module.toml").unlink()
    publish()
    before = sorted(lucy.modules.rglob("*"))
    for address, reason in ((repository, "it has no module.toml"), (tmp_path / "missing", "Git failed"),
                            ("https://example.com/1arm", "not the address"), ("https://example.com/random", "already has")):
        refused = lucy("add", address)
        assert refused.returncode == 1 and reason in refused.stderr
    assert [path for path in sorted(lucy.modules.rglob("*")) if path != lucy.modules] == before


@pytest.mark.parametrize("work", ["file", "commit", "stash", "detached commit"])
def test_the_work_of_the_user_is_never_deleted(lucy, shared, work):
    lucy("add", shared[0])
    program = lucy.modules / "addons" / "my_wave" / "program.py"
    if work == "detached commit":
        lucy.git("checkout", "-q", "--detach", cwd=program.parent)
    program.write_text("mine")
    if work == "stash":
        lucy.git("stash", cwd=program.parent)
    elif work != "file":
        lucy.git("commit", "-qam", "mine", cwd=program.parent)
    refused = lucy("remove", "my_wave")
    assert refused.returncode == 1 and "only on this computer" in refused.stderr and program.is_file()
    assert work == "stash" or program.read_text() == "mine"


def test_a_module_that_was_left_out_is_removed_by_its_name(lucy, shared):
    repository, publish = shared
    (repository / "module.toml").write_text("name = ")
    publish()
    assert "Skipped a module" in lucy("add", repository).stderr
    removed = lucy("remove", "my_wave")
    assert removed.returncode == 0, removed.stderr
    assert not (lucy.modules / "addons" / "my_wave").exists()


@pytest.mark.parametrize("is_built", [False, True])
def test_a_module_written_before_the_first_install_keeps_its_default_modules(lucy, is_built):
    """A clone built before Lucy had modules has every one of them."""
    (lucy.root / ".lucy" / "installed.json").unlink()
    if is_built:
        (lucy.root / "install").mkdir()
    assert lucy("new", "robot", "my_arm").returncode == 0
    assert lucy.installed()["modules"] == ["core", "random", *(["gazebo"] if is_built and lucy.is_clone else []), "my_arm"]


def test_lucy_dev_reads_the_env_file_of_a_clone(lucy):
    (lucy.root / ".env").write_text("PORT_CONTROL_PANEL=4100\nLUCY_DDS_PEERS=file\n")
    (lucy.root / "installer" / "lucy_dev.py").write_text(
        "import os\nprint(os.environ.get('PORT_CONTROL_PANEL'), os.environ['LUCY_DDS_PEERS'])")
    lucy.env.pop("PORT_CONTROL_PANEL", None)
    lucy.env["LUCY_DDS_PEERS"] = "shell"
    assert lucy("dev").stdout.split() == ["4100" if lucy.is_clone else "None", "shell"]


def test_a_module_git_cannot_update_stays_as_it_was(lucy, shared):
    repository, _ = shared
    lucy("add", repository)
    repository.rename(repository.with_name("gone"))
    updated = lucy("update")
    assert updated.returncode == 1 and "stays as it was" in updated.stderr and "my_wave" in lucy.installed()["modules"]


@pytest.mark.parametrize("lucy", ["clone"], indirect=True)
def test_a_clone_with_its_own_environment_updates_its_shared_modules(tmp_path, shared, lucy):
    """The pull puts back the pixi.toml of Lucy, without the `local` environment."""
    shutil.copy2(INSTALLER / "local_environment.py", lucy.root / "installer")
    manifest = lucy.root / "pixi.toml"
    tracked = '[environments]\nminimal = { features = ["core"], solve-group = "lucy" }\n# <<< generated\n'
    manifest.write_text(tracked)
    (lucy.root / "pixi.lock").touch()
    lucy.git("init", "-q", cwd=lucy.root)
    lucy.git("add", "pixi.toml", "pixi.lock", cwd=lucy.root)
    lucy.git("commit", "-qm", "base", cwd=lucy.root)
    upstream = tmp_path / "upstream"
    lucy.git("clone", "-q", str(lucy.root), str(upstream), cwd=tmp_path)
    lucy.git("remote", "add", "origin", str(upstream), cwd=lucy.root)
    lucy.git("fetch", "-q", cwd=lucy.root)
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=lucy.root, text=True).strip()
    lucy.git("branch", "-q", f"--set-upstream-to=origin/{branch}", cwd=lucy.root)
    repository, publish = shared
    assert lucy("add", repository.as_uri()).returncode == 0
    (repository / "program.py").write_text("faster")
    publish()
    catalog = json.loads(json.dumps(CATALOG))
    catalog["environments"] = [{"name": "minimal", "features": ["core"]}, {"name": "full", "features": ["core", "random"]}]
    (lucy.root / "installer" / "modules.json").write_text(json.dumps(catalog))
    (lucy.root / ".lucy" / "installed.json").write_text(json.dumps({**lucy.installed(), "environment": "local"}))
    manifest.write_text(tracked.replace("# <<<", 'local = { features = ["core"], solve-group = "lucy" }\n# <<<'))
    pixi = tmp_path / "bin" / "pixi"
    pixi.write_text(PIXI.replace("os.execv(", """if words[2] + " = " not in open("pixi.toml").read():
    sys.exit(f"unknown environment '{words[2]}'")
os.execv("""))
    updated = lucy("update")
    assert updated.returncode == 0, updated.stderr
    assert (lucy.modules / "addons" / "my_wave" / "program.py").read_text() == "faster"


def test_a_module_is_added_by_its_path_from_the_folder_of_the_user(lucy, shared, tmp_path):
    repository, _ = shared
    command = [sys.executable, str(lucy.root / "installer" / "lucy_cli.py")]
    if not lucy.is_clone:
        launcher = tmp_path / "home" / "lucy"
        shutil.copy2(INSTALLER / "prebuilt" / "lucy", launcher)
        pixi = tmp_path / "bin" / "pixi"
        pixi.write_text(PIXI.replace("os.execv(", f"""if words[:3] == ["run", "--locked", "lucy"]:
    os.execv(sys.executable, {command!r} + words[3:])
os.execv("""))
        command = [str(launcher)]
    added = subprocess.run([*command, "add", "./My-Wave"], cwd=repository.parent, capture_output=True, text=True,
                           env={**lucy.env, "PIXI_HOME": str(tmp_path / "none")}, stdin=subprocess.DEVNULL, timeout=60)
    assert added.returncode == 0, added.stderr
    assert (lucy.modules / "addons" / "my_wave" / "program.py").is_file()


def test_both_have_the_same_commands(lucy):
    commands = "add remove install update build new list dev stop doctor allow-usb"
    assert lucy("__complete").stdout.split() == commands.split()
    assert lucy("__complete", "new").stdout.split() == ["robot", "addon", "program"]
    assert "Lucy is not running." in lucy("stop").stdout


def test_a_new_module_cannot_take_the_name_of_one_of_another_kind(lucy):
    assert lucy("new", "robot", "my_arm").returncode == 0
    refused = lucy("new", "program", "my_arm")
    assert refused.returncode == 1 and "already has a module named my_arm" in refused.stderr
