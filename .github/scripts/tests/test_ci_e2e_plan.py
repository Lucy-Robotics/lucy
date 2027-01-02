import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "installer"))

from ci_e2e_plan import TWO_CLIENTS_CODE, plan
from ci_platforms import PLATFORMS
from module_selection import ROOT, catalog

CAT = catalog()


def test_docs_and_the_windows_app_alone_run_no_e2e():
    result = plan(["docs/INSTALL.md", "modules/addons/poses/README.md", "apps/windows/App.xaml.cs"], CAT)
    assert result == {"run": False, "modules": [], "robots": [], "platforms": [PLATFORMS["linux"]], "two_clients": False, "module_e2e": []}


def test_only_the_code_of_control_runs_the_two_clients_on_the_so101():
    for path in TWO_CLIENTS_CODE:
        assert (ROOT / path).exists(), path
        result = plan([path], CAT)
        assert result["two_clients"] and "so_arm101_urdf" in result["robots"], path
    for path in ("control_panel/src/App.tsx", "modules/core/api/src/video.rs", "modules/core/calibration/setup.py", "pixi.lock"):
        assert not plan([path], CAT)["two_clients"], path
    assert plan([], CAT, everything=True)["two_clients"]


def test_files_the_e2e_never_reads_run_no_e2e():
    result = plan([".github/dependabot.yml", ".github/workflows/ci.yml", "LICENSE", "modules/robots/inmoov_urdf/.gitignore",
                   "launcher/tests/test_status_polling.py", "modules/core/supervisor/test/test_bridge_process.py",
                   "control_panel/test/meshGlbParity.test.ts"], CAT)
    assert result["run"] is False
    assert result["module_e2e"] == []


def test_the_workflows_and_scripts_of_the_e2e_still_run_it():
    for path in (".github/workflows/e2e-minimal.yml", ".github/workflows/e2e-modules.yml", ".github/scripts/ci_panel_e2e_test.py",
                 "modules/core/ros2_control/test/test_joint_config.cpp"):
        assert plan([path], CAT)["run"] is True, path


def test_an_addon_is_tested_on_the_so101_with_the_addons_the_panel_e2e_drives():
    result = plan(["modules/addons/teleop_hand/panel/MediapipeHandTracker.tsx"], CAT)
    assert result["modules"] == ["core", "lucy", "control_panel", "emulator", "poses", "reset", "teleop_hand", "so_arm101_urdf"]
    assert result["robots"] == ["so_arm101_urdf"]
    assert result["module_e2e"] == []


def test_a_robot_is_tested_on_itself_only():
    result = plan(["modules/robots/inmoov_urdf/urdf/inmoov.urdf.xacro"], CAT)
    assert result["modules"] == ["core", "lucy", "control_panel", "emulator", "poses", "reset", "inmoov_urdf"]
    assert result["robots"] == ["inmoov_urdf"]


def test_core_runs_every_minimal_module_and_no_backend_e2e():
    result = plan(["modules/core/bringup/launch/lucy.launch.py"], CAT)
    assert result["modules"] == [
        "core", "lucy", "control_panel", "emulator", "cli", "poses", "random", "reset", "sensors", "teleop_hand",
        "inmoov_urdf", "so_arm101_urdf",
    ]
    assert result["robots"] == ["inmoov_urdf", "so_arm101_urdf"]
    assert result["module_e2e"] == []


def test_a_file_outside_the_modules_tests_everything():
    assert plan(["install.py"], CAT)["modules"] == plan(["modules/core/x"], CAT)["modules"]
    assert plan(["pixi.lock"], CAT)["modules"] == plan(["modules/core/x"], CAT)["modules"]


def test_hardware_runs_no_minimal_e2e():
    result = plan(["modules/backends/hardware/drivers/feetech/src/read.rs", "modules/backends/hardware/module.toml"], CAT)
    assert result["run"] is False
    assert result["module_e2e"] == []


def test_gazebo_runs_only_its_own_e2e_declared_in_its_folder():
    result = plan(["modules/backends/gazebo/ci/e2e.sh"], CAT)
    assert result["run"] is False
    assert result["module_e2e"][0] == {
        "name": "gazebo (linux)",
        "module": "gazebo",
        "runner": "ubuntu-latest",
        "pixi_env": "full",
        "modules": "core,lucy,control_panel,gazebo,poses,reset,so_arm101_urdf",
        "script": "modules/backends/gazebo/ci/e2e.sh",
    }
    assert [job["runner"] for job in result["module_e2e"]] == ["ubuntu-latest"]


def runners(result):
    return [p["runner"] for p in result["platforms"]]


def test_panel_code_alone_runs_one_minimal_e2e_on_linux():
    result = plan(["control_panel/src/hooks/useThrottledJointAngles.ts", "modules/addons/teleop_leader/panel/LeaderView.tsx"], CAT)
    assert result["run"] is True
    assert runners(result) == ["ubuntu-latest"]
    assert result["module_e2e"] == []


def test_emulator_code_runs_the_minimal_e2e_but_not_the_gazebo_one():
    result = plan(["modules/backends/emulator/src/emulator_system.cpp"], CAT)
    assert result["run"] is True
    assert result["robots"] == ["inmoov_urdf", "so_arm101_urdf"]
    assert result["module_e2e"] == []


def test_code_shared_by_the_platforms_runs_on_linux_only():
    for path in ("modules/core/bringup/launch/lucy.launch.py", "control_panel/yarn.lock", "pixi.lock", "launcher/state.py",
                 "modules/addons/poses/module.toml", "modules/core/ros2_control/src/hardware.cpp", "installer/host/system_ros.py"):
        assert runners(plan([path], CAT)) == ["ubuntu-latest"], path


def test_the_full_e2e_runs_every_platform_and_every_backend():
    result = plan([], CAT, everything=True)
    assert result["platforms"] == list(PLATFORMS.values())
    assert result["modules"] == plan(["modules/core/bringup/launch/lucy.launch.py"], CAT)["modules"]
    assert [job["name"] for job in result["module_e2e"]] == [
        "emulated_hardware (linux)", "emulated_hardware (macos)", "gazebo (linux)", "gazebo (linux-arm)",
        "mujoco (linux)", "mujoco (macos)", "robocar_urdf (linux)"]


def test_the_full_e2e_runs_on_the_given_platforms_only():
    result = plan([], CAT, everything=True, on=["linux", "windows"])
    assert result["platforms"] == [PLATFORMS["linux"], PLATFORMS["windows"]]
    assert {job["runner"] for job in result["module_e2e"]} <= {"ubuntu-latest", "windows-latest"}


def test_the_gamepad_and_the_launch_module_run_the_robocar_e2e_but_core_does_not():
    def jobs(path):
        return [job["name"] for job in plan([path], CAT)["module_e2e"]]

    assert jobs("modules/addons/teleop_gamepad/ros/lucy_teleop_gamepad/gamepad_node.py") == ["robocar_urdf (linux)"]
    assert jobs("modules/lucy/module.toml") == ["robocar_urdf (linux)"]
    assert jobs("modules/core/bringup/launch/lucy.launch.py") == []


def test_the_robocar_e2e_installs_the_gamepad_addon():
    [job] = plan(["modules/robots/robocar_urdf/scripts/robocar_emulator.py"], CAT)["module_e2e"]
    assert job["name"] == "robocar_urdf (linux)"
    assert {"robocar_urdf", "teleop_gamepad", "emulator", "control_panel"} <= set(job["modules"].split(","))


def test_windows_code_adds_windows_and_macos_code_adds_macos():
    assert runners(plan(["modules/core/calibration/lucy_calibration/windows_ports.py"], CAT)) == ["ubuntu-latest", "windows-latest"]
    assert runners(plan(["modules/core/x/scripts/start.ps1"], CAT)) == ["ubuntu-latest", "windows-latest"]
    assert runners(plan(["installer/macos/linker.py"], CAT)) == ["ubuntu-latest", "macos-latest"]
    assert runners(plan(["modules/core/ros2_control/src/windows/timer_resolution.cpp"], CAT)) == ["ubuntu-latest", "windows-latest"]
