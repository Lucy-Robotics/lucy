import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import local_environment as le  # noqa: E402

MANIFEST = """[environments]
minimal = { features = ["core"], solve-group = "lucy" }
# <<< generated
"""


def _clone(tmp_path, text=MANIFEST, git=True):
    root = tmp_path / "clone"
    root.mkdir()
    (root / "pixi.toml").write_text(text, encoding="utf-8")
    (root / "pixi.lock").write_text("tracked\n", encoding="utf-8")
    if git:
        upstream = tmp_path / "upstream.git"
        _git(tmp_path, "init", "-q", "--bare", str(upstream))
        _git(root, "init", "-q")
        _git(root, "add", ".")
        _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-qm", "base")
        _git(root, "remote", "add", "origin", str(upstream))
    return root


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True)


def _install_local(root):
    le.ensure(root, ["core", "ros_gui"])
    (root / "pixi.lock").write_text("relocked\n", encoding="utf-8")


def test_ensure_adds_the_local_line_inside_the_generated_block_once(tmp_path):
    root = _clone(tmp_path)
    assert le.ensure(root, ["core", "ros_gui"]) is True
    assert le.ensure(root, ["core", "ros_gui"]) is False
    text = (root / "pixi.toml").read_text(encoding="utf-8")
    assert text.count("local = ") == 1
    assert text.index('local = { features = ["core", "ros_gui"], solve-group = "lucy" }') < text.index(le.END)


def test_ensure_replaces_the_local_line_of_another_selection(tmp_path):
    root = _clone(tmp_path)
    le.ensure(root, ["core", "ros_gui"])
    assert le.ensure(root, ["core", "video_stream"]) is True
    text = (root / "pixi.toml").read_text(encoding="utf-8")
    assert text.count("local = ") == 1 and "video_stream" in text and "ros_gui" not in text


def test_restore_puts_back_the_tracked_manifest_and_lock_only_when_a_local_line_exists(tmp_path):
    root = _clone(tmp_path)
    assert le.restore(root) is False
    _install_local(root)
    assert le.restore(root) is True
    assert (root / "pixi.toml").read_text(encoding="utf-8") == MANIFEST
    assert (root / "pixi.lock").read_text(encoding="utf-8") == "tracked\n"


def test_restore_keeps_the_users_own_manifest_edits(tmp_path):
    root = _clone(tmp_path)
    _install_local(root)
    with (root / "pixi.toml").open("a", encoding="utf-8") as manifest:
        manifest.write("# my edit\n")
    assert le.restore(root) is False
    assert "# my edit" in (root / "pixi.toml").read_text(encoding="utf-8")


def test_restore_keeps_the_local_environment_when_the_fetch_fails(tmp_path):
    root = _clone(tmp_path)
    _install_local(root)
    _git(root, "remote", "set-url", "origin", str(tmp_path / "offline"))
    assert le.restore(root) is False
    assert "local = " in (root / "pixi.toml").read_text(encoding="utf-8")
    assert (root / "pixi.lock").read_text(encoding="utf-8") == "relocked\n"


def test_restore_leaves_a_clone_without_git_alone(tmp_path):
    root = _clone(tmp_path, git=False)
    _install_local(root)
    assert le.restore(root) is False
    assert "local = " in (root / "pixi.toml").read_text(encoding="utf-8")
