# SO-ARM101 URDF

ROS 2 **Jazzy** description package for the **SO-ARM101** 6-DOF follower arm
(STS3215 smart servos), integrated with Lucy bringup / ros2_control / Gazebo.

## Overview

Standalone robot package (selected via `robot_package:=so_arm101_urdf`) with:

- Calibrated kinematics from `so101_new_calib.urdf`
- ros2_control + `EmulatorSystem` (emulator backend) or `LucySystemHardware` (hardware backend)
- Gazebo Harmonic backend (`lucyctl start lucy.simulation@so_arm101_urdf`)
- Measured joint positions from the servos, and guided calibration in the control panel

## Features

- 6 revolute joints: `Rotation`, `Pitch`, `Elbow`, `Wrist_Pitch`, `Wrist_Roll`, `Jaw`
- Compressed GLB meshes under `description/robot_description/meshes/stl/{full,light}/` (shown in the control panel; RViz and Gazebo show none for now)
- Launch files: joint preview, control, RViz
- Robot definition (`config/robot_definition.yaml`, no physical limits) to the active preset (`~/.local/share/lucy/robots/so_arm101_urdf/hardware/active.yaml`) to ros2_control / controllers / joint limits generated in `~/.cache/lucy`

## Documentation

- Hardware setup (calibrate before Control Robot ON): [docs/HARDWARE_SETUP.md](docs/HARDWARE_SETUP.md)
- Package developer notes: [docs/DEVELOPER.md](docs/DEVELOPER.md)
- Install, run and robot selection: [repository README](../../../README.md)

## Contributing

See [CONTRIBUTING.md](../../../.github/CONTRIBUTING.md) and the [Code of Conduct](../../../.github/CODE_OF_CONDUCT.md).

## License

GNU GPL v3. See [LICENSE](LICENSE). The meshes and the upstream URDF geometry are Apache-2.0 (SO-ARM100), see [`description/robot_description/LICENSE-ASSETS.md`](description/robot_description/LICENSE-ASSETS.md).

## Acknowledgments

- [TheRobotStudio / SO-ARM100](https://github.com/TheRobotStudio/SO-ARM100): SO101 simulation URDF lineage

## Contact

- Email: [contact@lucy-robotics.com](mailto:contact@lucy-robotics.com)
- GitHub: [Lucy Robotics](https://github.com/Lucy-Robotics)
