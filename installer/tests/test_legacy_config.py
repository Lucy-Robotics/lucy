import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from legacy_config import move_legacy_config  # noqa: E402


def test_the_install_profile_left_in_workspace_config_moves_to_launcher_config(tmp_path):
    old = tmp_path / "workspace" / "config" / "install.profile.json"
    old.parent.mkdir(parents=True)
    old.write_text('{"profile": "full"}')
    moved = tmp_path / "launcher" / "config" / "install.profile.json"
    assert move_legacy_config(tmp_path) == [moved]
    assert not old.exists() and moved.read_text() == '{"profile": "full"}'


def test_a_newer_file_in_launcher_config_is_never_overwritten(tmp_path):
    old = tmp_path / "workspace" / "config" / "install.profile.json"
    new = tmp_path / "launcher" / "config" / "install.profile.json"
    for path, text in ((old, "old"), (new, "new")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    assert move_legacy_config(tmp_path) == []
    assert new.read_text() == "new" and old.read_text() == "old"


def test_a_clone_without_legacy_files_moves_nothing(tmp_path):
    assert move_legacy_config(tmp_path) == []
