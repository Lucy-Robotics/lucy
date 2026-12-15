# Zeroth BRIDGE URDF

ROS 2 **Jazzy** description package for the **Zeroth BRIDGE** (小桥) 21-DoF open-source
humanoid, integrated with Lucy bringup / ros2_control.

## Overview

Standalone robot package (selected via `robot_package:=zeroth_bridge_urdf`) with:

- Joint names and limits from [OpenBridge-Robot-Hub](https://github.com/Zeroth-OpenBridge/OpenBridge-Robot-Hub)
- Torque and speed limits from the [BRIDGE paper](https://arxiv.org/abs/2609.03497), Table 3
- Primitive-shape links (no vendor URDF is published yet)
- ros2_control + `LucySystemHardware` (mock hardware)
- One controller per limb: left/right arm, left/right leg, waist

Gazebo and real-robot control are not part of this package yet.

## Documentation

- Package developer notes: [docs/DEVELOPER.md](docs/DEVELOPER.md)
- Workspace quickstart and robot selection: [repository README](../../../README.md)

## Code of Conduct

Please read and adhere to our [Code of Conduct](../../../.github/CODE_OF_CONDUCT.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

GNU GPL v3, see [LICENSE](LICENSE).

## Acknowledgments

- [Zeroth Robotics / OpenBridge](https://github.com/Zeroth-OpenBridge/openbridge): BRIDGE hardware and joint table
