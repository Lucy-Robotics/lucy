import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import local_environment as le  # noqa: E402

MANIFEST = """[environments]
minimal = { features = ["core"], solve-group = "lucy" }
# <<< generated
"""


def _clone(tmp_path, text=MANIFEST, git=True):
    (tmp_path / "pixi.toml").write_text(text, encoding="utf-8")
    if git:
        (tmp_path / ".git").mkdir()
    return tmp_path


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
    calls = []
    root = _clone(tmp_path)
    assert le.restore(root, lambda cmd, cwd: calls.append(cmd)) is False
    le.ensure(root, ["core", "ros_gui"])
    assert le.restore(root, lambda cmd, cwd: calls.append(cmd)) is True
    assert calls == [["git", "checkout", "--", "pixi.toml", "pixi.lock"]]


def test_restore_leaves_a_clone_without_git_alone(tmp_path):
    root = _clone(tmp_path, git=False)
    le.ensure(root, ["core", "ros_gui"])
    assert le.restore(root, lambda cmd, cwd: (_ for _ in ()).throw(AssertionError(cmd))) is False
