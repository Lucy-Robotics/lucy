# core

The essential ROS 2 Jazzy packages of Lucy. Each folder is one ament package; the package names keep their `lucy_` prefix.

| Folder | Package | Role |
|--------|---------|------|
| [bringup](bringup/) | `lucy_bringup` | Main launch (`lucy.launch.py`) and the web API stack (`web_ros_api.launch.py`: rosbridge and the config pipeline). |
| [config_pipeline](config_pipeline/) | `lucy_config_pipeline` | Config and mesh services, `ConfigurePipeline` action (validate, generate, build and flash firmware). |
| [config_generator](config_generator/) | `lucy_config_generator` | Hardware YAML to firmware config, `ros2_control` xacro and `controllers.yaml`. |
| [calibration](calibration/) | `lucy_calibration` | Config store, seeding, calibration rules and `calibration_node`. |
| [supervisor](supervisor/) | `lucy_control_supervisor` | Starts and restarts `robot_state_publisher`, `ros2_control_node`, the host bridges and the spawners. |
| [ros2_control](ros2_control/) | `lucy_ros2_control` | `LucySystemHardware` plugin (f32 shared memory), loaded on the emulator and hardware backends. |
| [msgs](msgs/) | `lucy_msgs` | Messages, services and actions. |

Optional packages (camera, CLI) are addons under [addons](../addons/). Robot packages are under [robots](../robots/).

## Build and test

Install and build the whole repo with `python3 install.py` (see the [root README](../../README.md)). Then, from the repo root:

```bash
pixi run build        # installed modules and panel, only what changed (-e full: every package)
pixi run test         # build, then colcon test
pixi run shell        # shell with the ROS overlay, for ros2 launch / ros2 topic
```

Do not use `rosdep`: dependencies come from `pixi.toml` (see [docs/pixi_setup.md](../../docs/pixi_setup.md)). `pyproject.toml` here holds the black configuration.

The flash phase of `lucy_config_pipeline` needs USB access to the Pico: see [config_pipeline/README.md](config_pipeline/README.md#flash-phase-rp2040).

## Documentation

| Doc | Contents |
|-----|----------|
| [docs/core/DEVELOPER.md](../../docs/core/DEVELOPER.md) | Package internals and extension checklist |
| [modules/backends/hardware/docs/ROS2_CONTROL.md](../backends/hardware/docs/ROS2_CONTROL.md) | ros2_control on Lucy (`LucySystemHardware`, topics, launches) |
| [docs/core/architecture/](../../docs/core/architecture/) | Config pipeline and shared-memory charts |
| [bringup/README.md](bringup/README.md) | Launch arguments, devices, tmux helpers |
| Each package README | Package details |
