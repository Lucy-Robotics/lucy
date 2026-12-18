# Emulator backend

The emulator runs the robot stack with no robot and no simulator. It is the default backend (`pixi run core`, or `backend:=emulator`) and it is part of [Core](../core/README.md): it has no package or dependency of its own, so it has no module folder here.

## How it works

The emulator loads the same ros2_control plugin as the real robot, `LucySystemHardware`, in loopback mode: each command comes back as the measured position.

1. [`lucy.launch.py`](../core/bringup/launch/lucy.launch.py) turns `backend:=emulator` into `use_mock_hardware:=true`.
2. The [generated ros2_control xacro](../core/config_generator/lucy_config_generator/templates/ros2_control.xacro.j2) then sets the plugin parameter `publish_actuators` to `false`.
3. [`lucy_system.cpp`](../core/ros2_control/src/lucy_system.cpp) reads that parameter. `read()` copies the command into the position, and the firmware link checks are off.
4. The [supervisor](../core/supervisor/README.md) starts the controllers without a host bridge, and does not wait for a calibration.

The calibration wizard drives a simulated arm, [`sim_backend.py`](../core/calibration/lucy_calibration/sim_backend.py).

## What it reproduces

| Same as the real robot | Not simulated |
|---|---|
| Controllers and `/joint_states` | Servo response: a joint follows its command with no lag |
| URDF and servo limits: a command past them is clamped | Gravity, load, collisions |
| Joint to servo mapping (offset, direction, scale) | Temperature, current, load, voltage and effort: always 0 |
| | Firmware, USB link and its failures |

Use [Gazebo](gazebo/) for physics, and the [hardware backend](hardware/README.md) for the real robot. The plugin is described in [ROS2_CONTROL.md](../../docs/core/ROS2_CONTROL.md#4-hardware-plugin-behavior-lucysystemhardware).
