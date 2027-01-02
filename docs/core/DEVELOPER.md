# Developer guide: core packages

ROS 2 **Jazzy**. For contributors who change the packages under [`modules/core/`](../../modules/core/) (launch files, nodes, `ros2_control` plugin, config pipeline). Install, launch and platform setup are in the [developer guide](../developer_lucy_packages.md).

Conventions follow common packaging practice ([REP-149](https://www.ros.org/reps/rep-0149.html): accurate `package.xml`, install rules, documented launch entry points).

## 1. Packages

| Folder | Package | Responsibility |
|--------|---------|----------------|
| `modules/core/bringup` | `lucy_bringup` | `lucy.launch.py` (emulator backend, RViz, domain; Gazebo and hardware run under lucyd) and `web_ros_api.launch.py` (lucy_api + config pipeline). |
| `modules/core/config_pipeline` | `lucy_config_pipeline` | Config and mesh services, `ConfigurePipeline` (validate, generate, build, flash, reload). |
| `modules/core/config_generator` | `lucy_config_generator` | Hardware YAML to per-board firmware config and `controllers.yaml`, plus the cache, joint rendering and `stack` command line every backend uses. |
| `modules/core/config_store` | `lucy_config_store` | Config store over the truth dir, and its seeding from `robot_definition.yaml`. |
| `modules/core/calibration` | `lucy_calibration` | Calibration rules, session and `calibration_node`. |
| `modules/core/supervisor` | `lucy_control_supervisor` | Owns `robot_state_publisher`, `ros2_control_node`, host bridges and spawners; restarts them. |
| `modules/drivers/control_chain/ros2_control_hardware` | `lucy_ros2_control_hardware` | `LucySystemHardware` plugin (f32 rad shared memory, `ActuatorSharedState`). |
| `modules/backends/emulator/ros` | `lucy_emulator` | Emulator backend: its ros2_control template, cache and `stack` command. |
| `modules/backends/hardware/ros` | `lucy_hardware` | Hardware backend: its ros2_control template, cache and `stack` command, limits check and calibration gate. |
| `modules/backends/gazebo/ros` | `lucy_gazebo` | Gazebo backend: its templates, cache, `stack` command, world and cameras. |
| `modules/core/msgs` | `lucy_msgs` | Messages, services, actions. |

Addons: `modules/addons/video_stream` (`camera_ros` in `ros/`, its control panel part in `panel/`), `modules/addons/oak_camera` (`lucy_oak_camera`), `modules/addons/device_camera` (`lucy_device_camera`) and `modules/addons/cli` (`lucy_cli`). Robot packages: `modules/robots/`.

## 2. Build and test

From the repo root:

```bash
pixi run build                                   # installed modules and panel, only what changed (-e full: every package)
pixi run colcon build --symlink-install --packages-select lucy_bringup   # one package
pixi run test                                    # build + colcon test (CI subset)
pixi run colcon test --packages-select lucy_config_pipeline --event-handlers console_direct+
```

`pixi run test` runs `.github/scripts/ci_colcon_test.sh`, which skips `lucy_cli`, `lucy_config_pipeline`, `lucy_control_supervisor` and `camera_ros`. The `ros` job of `.github/workflows/ci.yml` tests those three (lucy_cli has no tests) in a second step.

Do not use `rosdep`: add dependencies to `pixi.toml` ([pixi_setup.md](../pixi_setup.md)).

**Hygiene**

- **`package.xml`**: `exec_depend` for anything launched at runtime; `depend` / `buildtool_depend` for build-time Python/C++.
- **`CMakeLists.txt`** / `setup.py`: install everything consumers need under `share/${PROJECT_NAME}/` (or `lib/`) so `ros2 pkg prefix <pkg>` is sufficient.
- **Tests**: extend `ament_lint` / pytest / gtest when behaviour changes.
- **Version**: the only version is the root `version.txt`.

## 3. Package notes

### `lucy_bringup`

- Launch: `ros2 launch lucy_bringup lucy.launch.py --show-args`. Arguments are listed in [modules/core/bringup/README.md](../../modules/core/bringup/README.md).
- See `AUDIO.md` in the package. `realsense.launch.py` is in `camera_ros`, not included by `lucy.launch.py`.

### `lucy_ros2_control_hardware`

- Plugin `lucy_ros2_control_hardware/LucySystemHardware` (`lucy_ros2_control_hardware.xml`), C++ under `src/`, gtests under `test/`.
- Robot packages do not install controller YAML any more: each backend writes `controllers.yaml` and its ros2_control xacro into its cache (`~/.cache/lucy/robots/<robot_package>/<backend>/`).
- Lives in `modules/drivers/control_chain`, which the hardware and MuJoCo backends require: [ROS2_CONTROL.md](../../modules/backends/hardware/docs/ROS2_CONTROL.md).

### `lucy_config_generator`

- CLI: `generate_config` (see the package [README](../../modules/core/config_generator/README.md)).
- Tests: golden outputs for firmware config, xacro and controllers.

## 4. Extension checklist

1. New **runtime** dependency: `package.xml` of the affected package, and `pixi.toml` if RoboStack provides it.
2. New **launch or config** file: install rule in that package.
3. New **topic/service**: document it in the package `README.md`.
4. **Joints or controllers**: change the robot package under `modules/robots/` in the same PR (URDF, `config/robot_definition.yaml`).
