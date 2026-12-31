# launcher

The shell environment of Lucy's programs and the scripts that start them, with their tests.

## Commands

From the monorepo root:

```sh
pixi run -e default workspace-test
./launch_lucy.sh
```

`workspace-test` runs `launcher/tests` among other suites, and needs no build. `launcher/pytest.ini` sets the plugin options.

## Layout

- `scripts/dds_env.sh`, `gz_rendering_env.sh`: sourced by the Pixi activation
- `jetson.py`, `scripts/detect_jetson.sh`, `nix_gl_env.sh`: host GL libraries on NixOS and Jetson, for Gazebo, rqt and `lucy-cli`
- `scripts/robot_ros_env.sh`, `pixi_gui_launch.sh`, `pixi_dev_shell.sh`: ROS tools beside the robot lucyd runs
- `scripts/ros_doctor.py`, `orphan_nodes.py`, `windows_vc_runtime.py`: `lucy doctor`, the leftover check of the E2E, the C++ runtime on Windows
- `network_ips.py`: the addresses the control panel answers on
- `config/launcher_config.json`: empty, Lucy.exe up to 0.4 recognises a clone by it
- `tests`: pytest unit tests, one file per part
- `Lucy.py`, `launch_lucy.sh`, `.env.example` (repo root): entry points and the default ports

## Always

- Never move, torque-enable or take control of a real robot.
- Leave these to CI in `.github/scripts`: `ci_lucyd_e2e_test.py`, `ci_robot_checks.py`, `ci_graph_checks.py`, `ci_panel_checks.py`, `ci_panel_viewer.py` and `ci_stack.py`. They start and stop lucyd. `ci_colcon_test.sh` and `ci_colcon_test.py` are safe: they back `pixi run test-only`.
- Starting and stopping robots belongs to `apps/lucyd` and `installer/lucy_start.py`, not here.
- Add a test in `tests` for each change.
