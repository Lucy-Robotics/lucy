# Unitree G1 URDF

ROS 2 **Jazzy** description package for the **Unitree G1** 29-DoF humanoid,
integrated with Lucy bringup / ros2_control / Gazebo.

## Overview

Standalone robot package (selected via `robot_package:=unitree_g1_urdf`) with:

- Kinematics, inertia and meshes from Unitree's official `g1_29dof_rev_1_0.urdf`
- ros2_control + `LucySystemHardware` (mock hardware)
- Gazebo Harmonic simulation (pelvis pinned to the world)
- One controller per limb: left/right leg, waist, left/right arm

Real-robot control (Unitree SDK2 / DDS low-level bridge) is not part of this package yet.

## Documentation

- Package developer notes: [docs/DEVELOPER.md](docs/DEVELOPER.md)
- Workspace quickstart and robot selection: [repository README](../../../README.md)

## Code of Conduct

Please read and adhere to our [Code of Conduct](../../../.github/CODE_OF_CONDUCT.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Package code: GNU GPL v3, see [LICENSE](LICENSE).
URDF and meshes: BSD-3-Clause, Unitree Robotics, see
[description/robot_description/LICENSE-UNITREE](description/robot_description/LICENSE-UNITREE).

## Acknowledgments

- [Unitree Robotics / unitree_ros](https://github.com/unitreerobotics/unitree_ros/tree/master/robots/g1_description): G1 URDF and meshes

## Contact

- Email: [contact@lucy-robotics.com](mailto:contact@lucy-robotics.com)
- GitHub: [Lucy Robotics](https://github.com/Lucy-Robotics)
