import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import module_selection as ms  # noqa: E402
import install  # noqa: E402
from launcher import package  # noqa: E402

CAT = {
    "modules": [
        {"id": "core", "requires": [], "packages": ["lucy_msgs"], "pixi_feature": True},
        {"id": "emulator", "requires": ["core"], "packages": [], "pixi_feature": False},
        {"id": "gazebo", "requires": ["core"], "packages": [], "pixi_feature": True},
        {"id": "hardware", "requires": ["core"], "packages": ["lucy_host"], "pixi_feature": True},
        {"id": "teleop_hand", "requires": ["core", "emulator"], "packages": [], "pixi_feature": False},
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
    assert ms.resolve(["teleop_hand"], CAT) == ["core", "emulator", "teleop_hand"]
    assert ms.resolve([], CAT) == ["core"]
    with pytest.raises(ValueError, match="nope"):
        ms.resolve(["nope"], CAT)


@pytest.mark.parametrize("modules, env", [
    (["core", "teleop_hand", "cli"], "minimal"),
    (["core", "gazebo"], "gazebo"),
    (["core", "hardware", "teleop_hand"], "hardware"),
    (["core", "gazebo", "hardware"], "default"),
])
def test_the_smallest_environment_that_holds_the_selection(modules, env):
    assert ms.environment(modules, CAT) == env


TIERS = {
    "modules": [
        {"id": "core", "requires": [], "packages": [], "pixi_feature": True},
        {"id": "hardware", "requires": ["core"], "packages": [], "pixi_feature": True},
        {"id": "ros_gui", "requires": ["core"], "packages": [], "pixi_feature": True},
        {"id": "gazebo", "requires": ["core"], "packages": [], "pixi_feature": True},
    ],
    "environments": [
        {"name": "minimal", "features": ["core"]},
        {"name": "default", "features": ["core", "hardware"]},
        {"name": "full", "features": ["core", "gazebo", "hardware", "ros_gui"]},
    ],
    "base_features": ["build", "panel"],
}


@pytest.mark.parametrize("modules, env", [
    (["core"], "minimal"),
    (["core", "hardware"], "default"),
    (["core", "hardware", "ros_gui"], "local"),
    (["core", "ros_gui"], "local"),
    (["core", "hardware", "ros_gui", "gazebo"], "full"),
])
def test_an_addon_outside_default_gets_a_local_environment_not_full(modules, env):
    assert ms.environment(modules, TIERS) == env


def test_the_local_environment_is_minimal_plus_the_selection_in_full_order_then_the_base_features():
    assert ms.local_features(["core", "ros_gui", "hardware"], TIERS) == ["core", "hardware", "ros_gui", "build", "panel"]


def test_no_saved_selection_means_every_module_and_a_saved_one_is_kept(tmp_path):
    assert ms.selected(tmp_path, CAT) == ms.module_ids(CAT)
    ms.save(tmp_path, ["teleop_hand", "core"], CAT)
    assert json.loads((tmp_path / ms.CONFIG).read_text()) == {"modules": ["teleop_hand"]}
    installed = json.loads((tmp_path / ms.INSTALLED).read_text())
    assert installed == {"modules": ["core", "emulator", "teleop_hand"], "environment": "minimal"}
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["gazebo", "gone"]}))
    assert ms.picked(tmp_path, CAT) == ["gazebo"] and ms.selected(tmp_path, CAT) == ["core", "gazebo"]


def test_a_selection_saved_before_teleop_became_teleop_hand_keeps_it(tmp_path):
    (tmp_path / ".lucy").mkdir()
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["teleop", "cli"]}))
    (tmp_path / ms.INSTALLED).write_text(json.dumps({"modules": ["core", "teleop", "cli"]}))
    assert ms.picked(tmp_path, CAT) == ["teleop_hand", "cli"]
    assert ms.load(tmp_path) == ["core", "teleop_hand", "cli"]


def test_a_selection_saved_when_core_held_the_emulator_and_panel_keeps_them(tmp_path):
    cat = ms.catalog()
    (tmp_path / ".lucy").mkdir()
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["so_arm101_urdf"]}))
    (tmp_path / ms.INSTALLED).write_text(json.dumps({"modules": ["core", "so_arm101_urdf"]}))
    assert {"emulator", "control_panel"} <= set(ms.selected(tmp_path, cat))
    ms.save(tmp_path, ["so_arm101_urdf"], cat)
    assert not {"emulator", "control_panel"} & set(ms.selected(tmp_path, cat))


def test_a_new_clone_gets_mujoco_and_a_saved_choice_without_it_keeps_its_modules(tmp_path):
    cat = ms.catalog()
    default = ms.profile("default", cat)
    assert "mujoco" in default and "gazebo" not in default
    ms.save(tmp_path, [mid for mid in default if mid != "mujoco"], cat)
    assert "mujoco" not in ms.selected(tmp_path, cat)
    assert ms.current_environment(tmp_path) == "default"


@pytest.mark.parametrize("text", ['{"modules": "teleop_hand"}', '{"modules": ["teleop_hand",]}', "[]"])
def test_a_hand_edited_config_that_is_not_a_module_list_is_refused(tmp_path, text):
    (tmp_path / ".lucy").mkdir()
    (tmp_path / ms.CONFIG).write_text(text)
    with pytest.raises(ValueError, match="config.json"):
        ms.selected(tmp_path, CAT)


def test_the_launch_environment_is_the_one_install_built(tmp_path):
    ms.save(tmp_path, ["teleop_hand"], CAT)
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["gazebo", "hardware"]}))
    assert ms.current_environment(tmp_path) == "minimal"


def test_lucy_pixi_env_forces_the_environment_install_builds_and_records(tmp_path, monkeypatch):
    monkeypatch.setenv("LUCY_PIXI_ENV", "minimal-e2e")
    ms.save(tmp_path, ["teleop_hand"], CAT)
    assert ms.environment(["core", "gazebo"], CAT) == "minimal-e2e"
    assert ms.current_environment(tmp_path) == "minimal-e2e"


def test_unselected_packages_are_skipped_and_their_builds_pruned(tmp_path):
    (tmp_path / "install" / "lucy_cli").mkdir(parents=True)
    (tmp_path / "build" / "lucy_msgs").mkdir(parents=True)
    defaults = ms.write_colcon_defaults(tmp_path, ["core"], CAT)
    assert json.loads(defaults.read_text()) == {"build": {"packages-skip": ["lucy_cli", "lucy_host"]}}
    assert ms.prune_unselected(tmp_path, ["core"], CAT) == ["install/lucy_cli"]
    assert (tmp_path / "build" / "lucy_msgs").is_dir()


def test_the_tracked_catalog_resolves():
    cat = ms.catalog()
    assert ms.environment(ms.resolve([], cat), cat) == "minimal"
    assert ms.environment(ms.module_ids(cat), cat) == "full"
    assert ms.environment(ms.resolve(["hardware"], cat), cat) == "default"
    assert ms.environment(ms.resolve(["hardware", "ros_gui"], cat), cat) == "local"
    assert "gazebo" not in ms.local_features(ms.resolve(["hardware", "ros_gui"], cat), cat)
    envs = {name: ms.environment(ms.resolve(ms.profile(name, cat), cat), cat) for name in cat["profiles"]}
    assert envs == {"minimal": "minimal", "default": "default", "default_inmoov": "default", "default_car": "local",
                    "full": "full"}


def test_only_the_full_profile_has_the_sensors_page():
    assert [name for name, modules in ms.catalog()["profiles"].items() if "sensors" in modules] == ["full"]


def test_install_modules_flag_resolves_and_rejects_unknown_ids(capsys, monkeypatch):
    assert install.parse_args(["--modules", "teleop_hand, gazebo"]).modules == ["teleop_hand", "gazebo"]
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
    assert ["pixi", "run", "-e", "minimal", "ros-build"] in calls
    assert not any("firmware-setup" in c for c in calls)
    assert calls.index(["pixi", "run", "-e", "minimal", "rust-setup"]) < calls.index(["pixi", "run", "-e", "minimal", "ros-build"])
    skipped = json.loads(Path(install.os.environ.pop("COLCON_DEFAULTS_FILE")).read_text())["build"]["packages-skip"]
    assert "lucy_host" in skipped and "lucy_msgs" not in skipped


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


def test_a_profile_is_the_module_list_the_catalog_gives_it():
    cat = {**CAT, "profiles": {"minimal": ["core", "cli"]}}
    assert ms.profile("minimal", cat) == ["core", "cli"]
    with pytest.raises(ValueError, match="known: minimal"):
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
    assert ms.resolve(["so_arm101_urdf"], cat) == ["core", "lucy", "so_arm101_urdf"]
    assert ms.resolve(["so_arm101_urdf", "hardware"], cat) == [
        "core", "lucy", "hardware", "host", "control_chain", "feetech", "serial", "so_arm101_urdf"]


def test_mujoco_brings_the_control_chain_and_nothing_of_the_real_boards():
    cat = ms.catalog()
    robots = [m["id"] for m in cat["modules"] if m["module_type"] == "robot"]
    brought = [m for m in cat["modules"] if m["id"] in ms.resolve(["mujoco", *robots], cat)]
    assert not [m["id"] for m in brought if m["path"].startswith("modules/backends/hardware")]
    assert {"lucy_ros2_control_hardware", "lucy_feetech"} <= {p for m in brought for p in m["packages"]}


@pytest.mark.parametrize("backend", ["mujoco", "emulator", "hardware"])
def test_the_leader_arm_has_its_serial_library_with_every_backend(backend, monkeypatch):
    import tomllib

    monkeypatch.delenv("LUCY_PIXI_ENV", raising=False)
    cat = ms.catalog()
    modules = ms.resolve([backend, "teleop_leader", "so_arm101_urdf"], cat)
    name = ms.environment(modules, cat)
    features = next((e["features"] for e in cat["environments"] if e["name"] == name), ms.local_features(modules, cat))
    pixi = tomllib.loads((ROOT.parent / "pixi.toml").read_text())
    assert any("pyserial" in pixi["feature"][f].get("dependencies", {}) for f in features), name


def test_an_update_keeps_the_hardware_backend_that_came_with_mujoco_until_it_is_removed(tmp_path):
    cat = ms.catalog()
    (tmp_path / ".lucy").mkdir()
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["mujoco", "so_arm101_urdf"]}))
    (tmp_path / ms.INSTALLED).write_text(json.dumps(
        {"modules": ["core", "lucy", "hardware", "mujoco", "host", "feetech", "serial", "so_arm101_urdf"]}))
    ms.save(tmp_path, ms.picked(tmp_path, cat), cat)
    assert {"hardware", "host", "control_chain"} <= set(ms.selected(tmp_path, cat))
    ms.save(tmp_path, ["mujoco", "so_arm101_urdf"], cat)
    assert ms.selected(tmp_path, cat) == ["core", "lucy", "mujoco", "control_chain", "so_arm101_urdf"]


def test_an_update_does_not_bring_back_a_hardware_backend_taken_out_by_hand(tmp_path):
    cat = ms.catalog()
    (tmp_path / ".lucy").mkdir()
    (tmp_path / ms.CONFIG).write_text(json.dumps({"modules": ["so_arm101_urdf"]}))
    (tmp_path / ms.INSTALLED).write_text(json.dumps(
        {"modules": ["core", "lucy", "hardware", "host", "feetech", "serial", "so_arm101_urdf"]}))
    assert ms.picked(tmp_path, cat) == ["so_arm101_urdf"]


def test_adding_an_addon_without_ros_packages_leaves_the_colcon_build_cached(tmp_path):
    cat = ms.catalog()
    addon = next(m["id"] for m in cat["modules"] if m["module_type"] == "addon" and not m["packages"])
    before = ms.write_colcon_defaults(tmp_path, ms.resolve(["so_arm101_urdf"], cat), cat).read_bytes()
    after = ms.write_colcon_defaults(tmp_path, ms.resolve(["so_arm101_urdf", addon], cat), cat).read_bytes()
    assert before == after


def test_the_pixi_build_is_keyed_on_the_colcon_skip_list_and_the_panel_on_the_selection(tmp_path):
    import tomllib

    pixi = tomllib.loads((ROOT.parent / "pixi.toml").read_text())
    defaults = ms.write_colcon_defaults(tmp_path, [], ms.catalog()).relative_to(tmp_path).as_posix()
    for target in ("unix", "win-64"):
        inputs = pixi["feature"]["build"]["target"][target]["tasks"]["ros-build"]["inputs"]
        assert defaults in inputs and ms.INSTALLED.as_posix() not in inputs, target
    assert ms.INSTALLED.as_posix() in pixi["feature"]["panel"]["tasks"]["panel-build"]["inputs"]


def test_a_full_build_writes_an_empty_skip_list(tmp_path, monkeypatch):
    for name in ("ensure_macos_linker", "build_local_realsense_optional", "warm_up_macos_first_launch",
                 "setup_firmware_toolchain"):
        monkeypatch.setattr(install, name, lambda *a, **k: None)
    monkeypatch.setenv("COLCON_DEFAULTS_FILE", "")
    install.build_workspace(tmp_path, lambda cmd, **k: 0, log=lambda m: None)
    defaults = Path(install.os.environ["COLCON_DEFAULTS_FILE"])
    assert json.loads(defaults.read_text()) == {"build": {"packages-skip": []}}


def test_a_repair_clears_the_pixi_task_cache_so_the_build_runs_again(tmp_path):
    for folder in ("build", "install", ".pixi/task-cache-v0", ".pixi/envs"):
        (tmp_path / folder).mkdir(parents=True)
    install.remove_build_artifacts(tmp_path, log=lambda m: None)
    assert sorted(p.name for p in tmp_path.rglob("*")) == [".pixi", "envs"]


def test_pixi_run_build_skips_unselected_packages_except_in_the_full_env(tmp_path, monkeypatch):
    monkeypatch.delenv("LUCY_COLCON_DEFAULTS_WRITTEN", raising=False)
    monkeypatch.setattr(ms, "catalog", lambda root=None: CAT)
    ms.save(tmp_path, ["teleop_hand"], CAT)
    skipped = lambda: json.loads(ms.build_defaults(tmp_path).read_text())["build"]["packages-skip"]  # noqa: E731
    monkeypatch.setenv("PIXI_ENVIRONMENT_NAME", "default")
    assert skipped() == ["lucy_cli", "lucy_host"]
    monkeypatch.setenv("PIXI_ENVIRONMENT_NAME", "full")
    assert skipped() == []


def test_the_list_install_py_wrote_is_kept_by_the_build_task(tmp_path, monkeypatch):
    monkeypatch.setattr(ms, "catalog", lambda root=None: CAT)
    written = ms.write_colcon_defaults(tmp_path, ["core", "cli"], CAT)
    monkeypatch.setenv("PIXI_ENVIRONMENT_NAME", "full")
    monkeypatch.setenv("LUCY_COLCON_DEFAULTS_WRITTEN", "1")
    assert ms.build_defaults(tmp_path) == written
    assert json.loads(written.read_text())["build"]["packages-skip"] == ["lucy_host"]


def test_a_change_of_pixi_environment_rebuilds_from_scratch_once(tmp_path, monkeypatch):
    monkeypatch.setenv("COLCON_DEFAULTS_FILE", "")
    monkeypatch.setenv("LUCY_COLCON_DEFAULTS_WRITTEN", "")
    library = tmp_path / "install" / "lucy_msgs" / "lib.so"

    def prepare(env):
        monkeypatch.setenv("LUCY_PIXI_ENV", env)
        install.prepare_colcon(tmp_path, lambda m: None, ms.module_ids(CAT), CAT)
        kept = library.exists()
        library.parent.mkdir(parents=True, exist_ok=True)
        library.write_text("")
        return kept

    assert [prepare(env) for env in ("full", "full", "local", "local", "full")] == [False, True, False, True, False]
