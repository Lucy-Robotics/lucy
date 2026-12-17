import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "installer"))

from ci_e2e_plan import MINIMAL_E2E, MINIMAL_PLATFORMS, plan
from module_selection import catalog

CAT = catalog()


def test_docs_and_the_windows_app_alone_run_no_e2e():
    result = plan(["docs/INSTALL.md", "modules/addons/poses/README.md", "apps/windows/App.xaml.cs"], CAT)
    assert result == {"run": False, "modules": [], "robots": [], "platforms": MINIMAL_PLATFORMS, "module_e2e": []}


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
    assert {job["module"] for job in result["module_e2e"]} == {"gazebo"}


def test_a_file_outside_the_modules_tests_everything():
    assert plan(["install.py"], CAT) == plan(["modules/core/x"], CAT)
    assert plan(["pixi.lock"], CAT) == plan(["modules/core/x"], CAT)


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
    assert [job["runner"] for job in result["module_e2e"]] == ["ubuntu-latest", "ubuntu-24.04-arm"]


def test_panel_code_alone_runs_one_minimal_e2e_on_linux_and_keeps_the_gazebo_e2e():
    result = plan(["control_panel/src/hooks/useThrottledJointAngles.ts", "modules/addons/teleop_leader/panel/LeaderView.tsx"], CAT)
    assert result["run"] is True
    assert [p["runner"] for p in result["platforms"]] == ["ubuntu-latest"]
    assert {job["module"] for job in result["module_e2e"]} == {"gazebo"}


def test_a_panel_build_config_change_keeps_every_platform():
    for build_file in ("control_panel/vite.config.ts", "control_panel/package.json", "control_panel/yarn.lock"):
        assert plan(["control_panel/src/App.tsx", build_file], CAT)["platforms"] == MINIMAL_PLATFORMS


def test_panel_code_with_ros_code_keeps_every_platform_and_module_e2e():
    result = plan(["control_panel/src/App.tsx", "modules/core/bringup/launch/lucy.launch.py"], CAT)
    assert result["platforms"] == MINIMAL_PLATFORMS
    assert {job["module"] for job in result["module_e2e"]} == {"gazebo"}
