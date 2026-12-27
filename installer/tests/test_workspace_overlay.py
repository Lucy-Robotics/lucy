import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "workspace_overlay", Path(__file__).resolve().parents[1] / "workspace_overlay.py"
)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
drop_foreign_overlay = _MODULE.drop_foreign_overlay
built_in_another_env = _MODULE.built_in_another_env
note_build_env = _MODULE.note_build_env

DEFAULT = 'COLCON_CURRENT_PREFIX="/w/.pixi/envs/default"\n'
FULL = 'COLCON_CURRENT_PREFIX="/w/.pixi/envs/full"\n'


def _install(tmp_path, **scripts):
    (tmp_path / "install").mkdir()
    for name, text in scripts.items():
        (tmp_path / "install" / name.replace("_", ".")).write_text(text)
    return tmp_path / "install"


def test_a_setup_chaining_another_env_is_dropped_before_the_build(tmp_path):
    install = _install(tmp_path, setup_bash=FULL + DEFAULT, setup_sh=FULL + DEFAULT)
    assert sorted(p.name for p in drop_foreign_overlay(tmp_path, "full")) == ["setup.bash", "setup.sh"]
    assert not list(install.iterdir())


def test_a_setup_of_the_env_being_built_is_kept(tmp_path):
    install = _install(tmp_path, setup_bash=FULL, local_setup_bash=DEFAULT)
    assert drop_foreign_overlay(tmp_path, "full") == []
    assert sorted(p.name for p in install.iterdir()) == ["local.setup.bash", "setup.bash"]


def test_windows_paths_are_read_too(tmp_path):
    _install(tmp_path, setup_ps1='$env:X = "C:\\w\\.pixi\\envs\\default"\n')
    assert [p.name for p in drop_foreign_overlay(tmp_path, "full")] == ["setup.ps1"]


def test_no_install_folder_is_nothing_to_drop(tmp_path):
    assert drop_foreign_overlay(tmp_path, "full") == []


def _cmake_cache(tmp_path, text):
    (tmp_path / "build" / "lucy_msgs").mkdir(parents=True)
    (tmp_path / "build" / "lucy_msgs" / "CMakeCache.txt").write_text(text)


def test_a_library_of_another_env_is_found_in_a_build_without_a_note(tmp_path):
    _cmake_cache(tmp_path, FULL)
    assert built_in_another_env(tmp_path, "local") is True
    assert built_in_another_env(tmp_path, "full") is False


def test_a_noted_build_is_judged_on_its_note_not_on_a_parent_env_that_leaked(tmp_path):
    _cmake_cache(tmp_path, FULL + DEFAULT)
    note_build_env(tmp_path, "full")
    assert built_in_another_env(tmp_path, "full") is False
    assert built_in_another_env(tmp_path, "local") is True


def test_a_first_install_has_no_other_env(tmp_path):
    assert built_in_another_env(tmp_path, "local") is False
