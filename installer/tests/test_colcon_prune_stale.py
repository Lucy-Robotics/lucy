import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location("colcon_prune_stale", ROOT / "colcon_prune_stale.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cmake_build(ws, name, source):
    (ws / "build" / name).mkdir(parents=True)
    (ws / "build" / name / "CMakeCache.txt").write_text(f"CMAKE_HOME_DIRECTORY:INTERNAL={source.as_posix()}\n")
    (ws / "build" / name / "colcon_build.rc").write_text("0\n")


def test_moved_renamed_and_removed_packages_are_stale_and_current_ones_kept(tmp_path):
    module = _module()
    ws = tmp_path
    kept, moved = ws / "core" / "kept", ws / "addons" / "camera_ros"
    _cmake_build(ws, "kept", kept)
    _cmake_build(ws, "camera_ros", ws / "old" / "camera_ros")
    _cmake_build(ws, "old_name", ws / "old" / "old_name")
    (ws / "build" / "COLCON_IGNORE").write_text("")
    (ws / "build" / "lucy_firmware_target").mkdir()  # cargo cache, not a package
    for name in ("kept", "old_name"):
        (ws / "install" / name / "share" / "colcon-core" / "packages").mkdir(parents=True)
        (ws / "install" / name / "share" / "colcon-core" / "packages" / name).write_text("")
    (ws / "install" / "setup.bash").write_text("")

    stale = module.stale_entries(ws, {"kept": kept, "camera_ros": moved})

    assert stale == [ws / "build" / "camera_ros", ws / "build" / "old_name", ws / "install" / "old_name"]


def test_merge_install_drops_every_index_entry_of_a_removed_package(tmp_path):
    module = _module()
    share = tmp_path / "install" / "share"
    for path in ("colcon-core/packages/old", "colcon-core/packages/kept",
                 "ament_index/resource_index/packages/old", "ament_index/resource_index/packages/kept"):
        (share / path).parent.mkdir(parents=True, exist_ok=True)
        (share / path).write_text("")
    (share / "old").mkdir()

    stale = module.stale_entries(tmp_path, {"kept": tmp_path / "kept"})

    assert stale == [share / "colcon-core/packages/old", share / "old",
                     share / "ament_index/resource_index/packages/old"]


def test_the_packages_colcon_leaves_out_are_not_counted(tmp_path):
    defaults = tmp_path / "defaults.yaml"
    defaults.write_text('{"build": {"packages-skip": ["camera_ros"]}}')
    packages = {name: tmp_path / name for name in ("lucy_msgs", "camera_ros", "lucy_api")}
    assert _module().to_build(packages, str(defaults)) == ["lucy_msgs", "lucy_api"]
    assert len(_module().to_build(packages, None)) == 3
