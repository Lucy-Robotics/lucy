# reachy_mini_so101_humanoid_urdf

Reachy Mini SO101 humanoid for the Lucy workspace: a Reachy Mini torso and head with two SO101 arms and two SO101 legs.

- 23 actuated joints on three controllers: `body_controller` (body yaw, antennas), `arms_controller`, `legs_controller`
- Mock hardware and Gazebo supported; the boards are disabled placeholders until the robot is built

Select it with `robot_package:=reachy_mini_so101_humanoid_urdf` (or `LUCY_ROBOT_PACKAGE=reachy_mini_so101_humanoid_urdf`).
See [docs/DEVELOPER.md](docs/DEVELOPER.md) for joints, hardware status and regeneration.

Meshes come unchanged from [pollen-robotics/reachy_mini](https://github.com/pollen-robotics/reachy_mini) and
[TheRobotStudio/SO-ARM100](https://github.com/TheRobotStudio/SO-ARM100) (both Apache-2.0, licenses in
`description/robot_description/`). Everything else is GPL-3.0-or-later.
