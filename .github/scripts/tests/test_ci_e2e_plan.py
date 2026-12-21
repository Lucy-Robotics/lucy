import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "installer"))

from ci_e2e_plan import MINIMAL_E2E, plan
from ci_platforms import PLATFORMS
from module_selection import catalog

CAT = catalog()


def test_docs_and_the_windows_app_alone_run_no_e2e():
    result = plan(["docs/INSTALL.md", "modules/addons/poses/README.md", "apps/windows/App.xaml.cs"], CAT)
    assert result == {"run": False, "modules": [], "robots": [], "platforms": [PLATFORMS["linux"]], "module_e2e": []}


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


def test_an_addon_is_tested_on_the_so101_with_the_poses_the_panel_e2e_drives():
    result = plan(["modules/addons/teleop_hand/panel/MediapipeHandTracker.tsx"], CAT)
    assert result["modules"] == ["core", "poses", "teleop_hand", "so_arm101_urdf"]
    assert result["robots"] == ["so_arm101_urdf"]
    assert result["module_e2e"] == []


def test_a_robot_is_tested_on_itself_only():
    result = plan(["modules/robots/inmoov_urdf/urdf/inmoov.urdf.xacro"], CAT)
    assert result["modules"] == ["core", "poses", "inmoov_urdf"]
    assert result["robots"] == ["inmoov_urdf"]


def test_core_runs_every_minimal_module_and_every_module_e2e():
    result = plan(["modules/core/bringup/launch/lucy.launch.py"], CAT)
    assert result["modules"] == MINIMAL_E2E
    assert result["robots"] == ["inmoov_urdf", "so_arm101_urdf"]
    assert {job["module"] for job in result["module_e2e"]} == {"gazebo", "mujoco"}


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
        "modules": "core,gazebo,poses,so_arm101_urdf",
        "script": "modules/backends/gazebo/ci/e2e.sh",
    }
    assert [job["runner"] for job in result["module_e2e"]] == ["ubuntu-latest"]


def runners(result):
    return [p["runner"] for p in result["platforms"]]


def test_panel_code_alone_runs_one_minimal_e2e_on_linux_and_keeps_the_simulator_e2e():
    result = plan(["control_panel/src/hooks/useThrottledJointAngles.ts", "modules/addons/teleop_leader/panel/LeaderView.tsx"], CAT)
    assert result["run"] is True
    assert runners(result) == ["ubuntu-latest"]
    assert [job["name"] for job in result["module_e2e"]] == ["gazebo (linux)", "mujoco (linux)"]


def test_python_ros_code_runs_on_linux_only():
    assert runners(plan(["modules/core/bringup/launch/lucy.launch.py"], CAT)) == ["ubuntu-latest"]


def test_what_differs_between_platforms_runs_on_every_platform():
    for path in ("control_panel/vite.config.ts", "control_panel/yarn.lock", "pixi.lock", "modules/addons/poses/module.toml",
                 "modules/core/ros2_control/src/windows/timer_resolution.cpp", "installer/host/system_ros.py", "Lucy.py",
                 ".github/workflows/e2e-minimal.yml"):
        result = plan([path], CAT)
        assert result["platforms"] == list(PLATFORMS.values()), path


def test_every_platform_runs_each_simulator_e2e_where_its_module_declares_it():
    result = plan(["modules/core/ros2_control/src/hardware.cpp"], CAT)
    assert [job["name"] for job in result["module_e2e"]] == [
        "gazebo (linux)", "gazebo (linux-arm)", "mujoco (linux)", "mujoco (macos)",
    ]


def test_windows_code_adds_windows_and_macos_code_adds_macos():
    assert runners(plan(["modules/core/calibration/lucy_calibration/windows_ports.py"], CAT)) == ["ubuntu-latest", "windows-latest"]
    assert runners(plan(["modules/core/x/scripts/start.ps1"], CAT)) == ["ubuntu-latest", "windows-latest"]
    assert runners(plan(["modules/core/x/macos/linker.py"], CAT)) == ["ubuntu-latest", "macos-latest"]
