"""The commands of lucy: each test runs in a Lucy that was compiled, and in one with its packages."""

import json
import shutil
import sys

import pytest
from lucy_folder import INSTALLER, PIXI, Lucy

sys.path.insert(0, str(INSTALLER))
import module_commands  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-in for pixi")


@pytest.fixture(params=["compiled", "packages"])
def lucy(request, tmp_path):
    return Lucy(tmp_path, has_packages=request.param == "packages")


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
    lucy.publish()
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
    assert added.returncode == 0, added.stderr
    assert lucy.built() == (["lucy_gazebo"] if lucy.has_packages else [""])


def test_the_ros_code_of_a_shared_module_is_compiled(lucy, shared):
    repository, publish = shared
    (repository / "package.xml").write_text("<package><name>my_wave</name></package>")
    publish()
    assert lucy("add", repository).returncode == 0
    assert lucy.built() == (["my_wave"] if lucy.has_packages else [""])


def test_a_module_of_the_catalog_is_added_by_its_name(lucy):
    added = lucy("add", "gazebo")
    assert added.returncode == 0, added.stderr
    assert lucy.built() == (["lucy_gazebo"] if lucy.has_packages else ["--modules core,random,gazebo"])
    assert "unknown module(s) nope" in lucy("add", "nope").stderr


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
    assert lucy.installed()["modules"] == ["core", "random", *(["camera", "gazebo", "board"] if is_built else []), "my_arm"]


def test_lucy_dev_reads_the_env_file(lucy):
    (lucy.root / ".env").write_text("PORT_CONTROL_PANEL=4100\nLUCY_DDS_PEERS=file\n")
    (lucy.root / "installer" / "lucy_dev.py").write_text(
        "import os\nprint(os.environ.get('PORT_CONTROL_PANEL'), os.environ['LUCY_DDS_PEERS'])")
    lucy.env.pop("PORT_CONTROL_PANEL", None)
    lucy.env["LUCY_DDS_PEERS"] = "shell"
    assert lucy("dev").stdout.split() == ["4100", "shell"]


def test_a_module_git_cannot_update_stays_as_it_was(lucy, shared):
    repository, _ = shared
    lucy.publish()
    lucy("add", repository)
    repository.rename(repository.with_name("gone"))
    updated = lucy("update")
    assert updated.returncode == 1 and "stays as it was" in updated.stderr and "my_wave" in lucy.installed()["modules"]


@pytest.mark.parametrize("lucy", ["compiled"], indirect=True)
def test_a_clone_with_its_own_environment_updates_its_shared_modules(tmp_path, shared, lucy):
    """The pull puts back the pixi.toml of Lucy, without the `local` environment."""
    manifest = lucy.root / "pixi.toml"
    tracked = '[environments]\nminimal = { features = ["core"], solve-group = "lucy" }\n# <<< generated\n'
    manifest.write_text(tracked)
    (lucy.root / "pixi.lock").touch()
    catalog = json.loads((lucy.root / "installer" / "modules.json").read_text())
    catalog["environments"] = [{"name": "minimal", "features": ["core"]}, {"name": "full", "features": ["core", "random"]}]
    (lucy.root / "installer" / "modules.json").write_text(json.dumps(catalog))
    lucy.git("add", ".", cwd=lucy.root)
    lucy.git("commit", "-qm", "base", cwd=lucy.root)
    lucy.publish()
    repository, publish = shared
    assert lucy("add", repository.as_uri()).returncode == 0
    (repository / "program.py").write_text("faster")
    publish()
    (lucy.root / ".lucy" / "installed.json").write_text(json.dumps({**lucy.installed(), "environment": "local"}))
    manifest.write_text(tracked.replace("# <<<", 'local = { features = ["core"], solve-group = "lucy" }\n# <<<'))
    pixi = lucy.bin / "pixi"
    pixi.write_text(PIXI.replace("    os.execv(", """    if words[2] + " = " not in open("pixi.toml").read():
        sys.exit(f"unknown environment '{words[2]}'")
    os.execv("""))
    updated = lucy("update")
    assert updated.returncode == 0, updated.stderr
    assert (lucy.modules / "addons" / "my_wave" / "program.py").read_text() == "faster"


def test_a_module_is_added_by_its_path_from_the_folder_of_the_user(lucy, shared):
    repository, _ = shared
    added = lucy("add", "./My-Wave", cwd=repository.parent)
    assert added.returncode == 0, added.stderr
    assert (lucy.modules / "addons" / "my_wave" / "program.py").is_file()


def test_the_commands_of_lucy(lucy):
    commands = "add remove install update build new list dev stop doctor allow-usb uninstall help"
    assert lucy("__complete").stdout.split() == commands.split()
    assert lucy("__complete", "new").stdout.split() == ["robot", "addon", "program"]
    assert "Lucy is not running." in lucy("stop").stdout


def test_a_new_module_cannot_take_the_name_of_one_of_another_kind(lucy):
    assert lucy("new", "robot", "my_arm").returncode == 0
    refused = lucy("new", "program", "my_arm")
    assert refused.returncode == 1 and "already has a module named my_arm" in refused.stderr
