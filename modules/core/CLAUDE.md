# core

The essential ROS 2 Jazzy packages of Lucy. Each folder is one ament package named `lucy_<folder>` or as listed below.

## Commands

From the monorepo root, in the pixi environment:

```sh
pixi run -e full build
pixi run -e full test-only
pixi run -e full colcon test --return-code-on-test-failure --packages-select lucy_config_pipeline lucy_control_supervisor camera_ros
black --check --diff modules/core modules/addons
```

`test-only` skips the second package list, so CI runs it as a separate step. `modules/core/pyproject.toml` holds the black config. Do not use `rosdep`: dependencies come from `modules/core/module.toml`.

## Layout

- `config_generator` (`lucy_config_generator`): hardware YAML to firmware config, ros2_control xacro and `controllers.yaml`
- `config_pipeline` (`lucy_config_pipeline`): config store, services, build and flash action
- `calibration` (`lucy_calibration`): calibration rules and `calibration_node`
- `supervisor` (`lucy_control_supervisor`): starts and restarts robot_state_publisher, ros2_control_node, bridges and spawners
- `msgs` (`lucy_msgs`): messages, services and the pipeline action
- Addon packages (`camera_ros`, `lucy_cli`) are in `modules/addons/video_stream/ros` and `modules/addons/cli/ros`
- The Gazebo backend is `modules/backends/gazebo`: lucyd units, worlds and plugins

## Always

- Never move, torque-enable or take control of a real robot. Start `lucy.emulator@<robot>`, or `lucy.simulation@<robot>` for Gazebo. Never start a `<robot>.robot@<instance>` unit on a connected board, nor run the pipeline flash phase against it.
- Search `control_panel` and `modules/addons` before changing `lucy_msgs` or the `/config/*`, `/lucy/*` and `/lucy_control/*` names.
- The shared memory name and layout (`modules/backends/hardware/ros2_control_hardware/src/shared_memory_channel.cpp`) match `modules/backends/hardware/common/host` and `common/core`.
- Host bridge names (`supervisor/lucy_control_supervisor/bridges.py`) match the firmware packages in `modules/backends/hardware/firmwares`.
- The hardware YAML schema (`config_generator/lucy_config_generator`) is read by `robots` and `control_panel`.
