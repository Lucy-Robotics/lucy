import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "workspace_overlay", Path(__file__).resolve().parents[1] / "workspace_overlay.py"
)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
drop_foreign_overlay = _MODULE.drop_foreign_overlay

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
