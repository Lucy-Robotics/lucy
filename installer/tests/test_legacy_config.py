import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from legacy_config import move_legacy_config  # noqa: E402


def test_launcher_override_left_in_workspace_config_moves_to_launcher_config(tmp_path):
    old = tmp_path / "workspace" / "config" / "launcher_config.json.local"
    old.parent.mkdir(parents=True)
    old.write_text('{"packages": []}')
    assert move_legacy_config(tmp_path) == [tmp_path / "launcher" / "config" / "launcher_config.json.local"]
    assert not old.exists()
    assert (tmp_path / "launcher" / "config" / "launcher_config.json.local").read_text() == '{"packages": []}'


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
