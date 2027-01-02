# Emulator backend

The emulator runs a robot with no hardware and no physics: each joint takes the position it is told to take. Lucy starts on it by default.

## How it works

`lucy.emulator@<robot>` starts the same robot model and controllers as the real robot. Only the last step changes: the commands go to [`EmulatorSystem`](emulator_control/src/emulator_system.cpp), a ros2_control plugin, instead of the servos.

1. `emulator.urdf@` writes the robot description, with `EmulatorSystem` as its hardware, and `controllers.yaml`.
2. `emulator.control@` runs ros2_control with that plugin: at each cycle, the position of a joint becomes its last command, kept within the servo limits.
3. `emulator.controllers@` starts the controllers of the robot.

These units are declared in [`module.toml`](module.toml) and run by [lucyd](../../../docs/architecture/lucyd.md).

## What it reproduces

| Same as the real robot | Not simulated |
|---|---|
| Controllers and `/joint_states` | Servo response: a joint follows its command with no delay |
| Servo limits: a command past them is clamped | Gravity and collisions |
| | Temperature, current, load and effort: always 0 |
| | Firmware, USB link and their failures |

For physics, use the Gazebo backend. For the real robot, use the [hardware backend](../hardware/README.md).
