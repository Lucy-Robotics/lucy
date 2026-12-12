import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import module_selection as ms  # noqa: E402
import install  # noqa: E402
from launcher import package  # noqa: E402

CAT = {
    "modules": [
        {"id": "core", "requires": [], "packages": ["lucy_msgs"], "pixi_feature": True},
        {"id": "emulator", "requires": ["core"], "packages": [], "pixi_feature": False},
        {"id": "gazebo", "requires": ["core"], "packages": [], "pixi_feature": True},
        {"id": "hardware", "requires": ["core"], "packages": ["lucy_linux_bridge"], "pixi_feature": True},
        {"id": "teleop", "requires": ["core", "emulator"], "packages": [], "pixi_feature": False},
        {"id": "cli", "requires": ["core"], "packages": ["lucy_cli"], "pixi_feature": False},
    ],
    "environments": [
        {"name": "minimal", "features": ["core"]},
        {"name": "gazebo", "features": ["core", "gazebo"]},
        {"name": "hardware", "features": ["core", "hardware"]},
        {"name": "default", "features": ["core", "gazebo", "hardware"]},
    ],
}


def test_resolve_adds_core_and_dependencies_in_catalog_order():
    assert ms.resolve(["teleop"], CAT) == ["core", "emulator", "teleop"]
    assert ms.resolve([], CAT) == ["core"]
    with pytest.raises(ValueError, match="nope"):
        ms.resolve(["nope"], CAT)


@pytest.mark.parametrize("modules, env", [
    (["core", "teleop", "cli"], "minimal"),
    (["core", "gazebo"], "gazebo"),
    (["core", "hardware", "teleop"], "hardware"),
    (["core", "gazebo", "hardware"], "default"),
])
def test_the_smallest_environment_that_holds_the_selection(modules, env):
    assert ms.environment(modules, CAT) == env


def test_no_saved_selection_means_every_module_and_a_saved_one_is_kept(tmp_path):
    assert ms.selected(tmp_path, CAT) == ms.module_ids(CAT)
    ms.save(tmp_path, ["teleop", "core"], CAT)
    assert json.loads((tmp_path / ms.CONFIG).read_text()) == {"modules": ["teleop"]}
    installed = json.loads((tmp_path / ms.INSTALLED).read_text())
    assert installed == {"modules": ["core", "emulator", "teleop"], "environment": "minimal"}
    # A picked module that left the repo drops out.
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["gazebo", "gone"]}))
    assert ms.picked(tmp_path, CAT) == ["gazebo"] and ms.selected(tmp_path, CAT) == ["core", "gazebo"]


@pytest.mark.parametrize("text", ['{"modules": "teleop"}', '{"modules": ["teleop",]}', "[]"])
def test_a_hand_edited_config_that_is_not_a_module_list_is_refused(tmp_path, text):
    (tmp_path / ".lucy").mkdir()
    (tmp_path / ms.CONFIG).write_text(text)
    with pytest.raises(ValueError, match="config.json"):
        ms.selected(tmp_path, CAT)


def test_the_launch_environment_is_the_one_install_built(tmp_path):
    ms.save(tmp_path, ["teleop"], CAT)
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["gazebo", "hardware"]}))
    assert ms.current_environment(tmp_path) == "minimal"


def test_unselected_packages_are_skipped_and_their_builds_pruned(tmp_path):
    (tmp_path / "install" / "lucy_cli").mkdir(parents=True)
    (tmp_path / "build" / "lucy_msgs").mkdir(parents=True)
    defaults = ms.write_colcon_defaults(tmp_path, ["core"], CAT)
    assert json.loads(defaults.read_text()) == {"build": {"packages-skip": ["lucy_cli", "lucy_linux_bridge"]}}
    assert ms.prune_unselected(tmp_path, ["core"], CAT) == ["install/lucy_cli"]
    assert (tmp_path / "build" / "lucy_msgs").is_dir()


def test_the_tracked_catalog_resolves():
    cat = ms.catalog()
    assert ms.environment(ms.resolve([], cat), cat) == "minimal"
    assert ms.environment(ms.module_ids(cat), cat) == "full"
    assert ms.environment(ms.resolve(["hardware", "video_stream"], cat), cat) == "default"


def test_install_modules_flag_resolves_and_rejects_unknown_ids(capsys, monkeypatch):
    assert install.parse_args(["--modules", "teleop, gazebo"]).modules == ["teleop", "gazebo"]
    monkeypatch.setattr(install.module_selection, "load", lambda _root: ["core"])
    assert install.parse_args([]).modules is None
    monkeypatch.setattr(install.module_selection, "load", lambda _root: None)
    monkeypatch.setattr(install, "ROOT", Path("/nonexistent"))
    assert install.parse_args([]).modules == install.parse_args(["--profile", "default"]).modules
    with pytest.raises(SystemExit):
        install.parse_args(["--modules", "nope"])
    assert "unknown module(s) nope" in capsys.readouterr().err


def test_pixi_commands_always_name_the_environment():
    assert install.pixi_command(["run", "build"], "minimal") == ["pixi", "run", "-e", "minimal", "build"]
    assert install.pixi_command(["install"], "default") == ["pixi", "install", "-e", "default"]
    assert install.pixi_command(["lock"], "gazebo") == ["pixi", "lock"]


def test_minimal_build_skips_firmware_and_writes_colcon_defaults(tmp_path, monkeypatch):
    calls = []
    for name in ("ensure_macos_linker", "build_local_realsense_optional", "warm_up_macos_first_launch"):
        monkeypatch.setattr(install, name, lambda *a, **k: None)
    monkeypatch.delenv("COLCON_DEFAULTS_FILE", raising=False)
    install.build_workspace(tmp_path, lambda cmd, **k: calls.append(cmd) or 0, log=lambda m: None,
                            modules=["core", "emulator"])
    assert ["pixi", "run", "-e", "minimal", "build"] in calls
    assert not any("firmware-setup" in c for c in calls)
    skipped = json.loads(Path(install.os.environ.pop("COLCON_DEFAULTS_FILE")).read_text())["build"]["packages-skip"]
    assert "lucy_linux_bridge" in skipped and "lucy_msgs" not in skipped


def test_launcher_hides_packages_of_unselected_modules(tmp_path, monkeypatch):
    selection = tmp_path / "installed.json"
    monkeypatch.setattr(package.constants, "INSTALLED_MODULES_FILE", selection)
    gazebo = {"id": "gazebo", "requires_module": "gazebo"}
    assert package._pkg_visible(gazebo, dev_mode=False)
    selection.write_text(json.dumps({"modules": ["core"]}))
    assert not package._pkg_visible(gazebo, dev_mode=False)
    assert package._pkg_visible({"id": "core"}, dev_mode=False)


def test_hardware_sets_up_the_firmware_toolchain_in_the_selected_environment(tmp_path, monkeypatch):
    calls = []
    for name in ("ensure_macos_linker", "build_local_realsense_optional", "warm_up_macos_first_launch"):
        monkeypatch.setattr(install, name, lambda *a, **k: None)
    monkeypatch.delenv("LUCY_SKIP_FIRMWARE_SETUP", raising=False)
    install.build_workspace(tmp_path, lambda cmd, **k: calls.append(cmd) or 0, log=lambda m: None,
                            modules=["core", "hardware"])
    install.os.environ.pop("COLCON_DEFAULTS_FILE", None)
    assert calls[0] == ["pixi", "run", "-e", "default", "firmware-setup"]


def test_a_profile_is_the_portal_defaults_plus_its_environment():
    cat = {**CAT, "modules": [{**m, "default": m["id"] == "cli"} for m in CAT["modules"]]}
    assert ms.profile("minimal", cat) == ["core", "cli"]
    assert ms.profile("hardware", cat) == ["core", "hardware", "cli"]
    assert ms.profile("default", cat) == ms.module_ids(cat)
    with pytest.raises(ValueError):
        ms.profile("nope", cat)


def test_a_when_requirement_comes_once_its_module_is_in():
    cat = {"modules": [
        {"id": "core", "requires": []},
        {"id": "hardware", "requires": ["core"]},
        {"id": "bridge", "requires": ["core", "hardware"]},
        {"id": "arm", "requires": ["core"], "when": {"hardware": ["bridge"]}},
    ]}
    assert ms.resolve(["arm"], cat) == ["core", "arm"]
    assert ms.resolve(["arm", "hardware"], cat) == ["core", "hardware", "bridge", "arm"]
    assert ms.required_by("bridge", ["core", "hardware", "bridge", "arm"], cat) == ["arm"]


def test_a_robot_brings_its_firmware_and_drivers_only_with_hardware():
    cat = ms.catalog()
    assert ms.resolve(["so_arm101_urdf"], cat) == ["core", "so_arm101_urdf"]
    assert ms.resolve(["so_arm101_urdf", "hardware"], cat) == [
        "core", "hardware", "linux_bridge", "feetech", "serial", "so_arm101_urdf"]
