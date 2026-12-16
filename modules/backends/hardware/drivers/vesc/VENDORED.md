# Vendored code

Plain copy of the files, from the robocar repository (`Robocar_ROS2/ros2_ws/src/third_party`), where they were copied on 2026-09-24.
These packages are not published in RoboStack.

| Folder | Origin | Branch | Commit (date) | License |
|---|---|---|---|---|
| `vesc/` | https://github.com/f1tenth/vesc | `jazzy` | `1bc8251296abb3936da5f30821b6311d67e861b7` (2025-02-18) | BSD |
| `ackermann_mux/` | https://github.com/f1tenth/ackermann_mux | `foxy-devel` | `b3c0b083ac03aa8c648537d7e4d22608fcd3440c` (2021-11-10) | Apache 2.0 |

The `vesc` metapackage is left out.

## Changes to the copied code

Each change in the code is marked `[robocar]`.

### `vesc/vesc_ackermann`: watchdog in `ackermann_to_vesc`
- Files: `src/ackermann_to_vesc.cpp`, `include/vesc_ackermann/ackermann_to_vesc.hpp`.
- New parameter `cmd_timeout` (s, 0 disables it, the upstream behaviour). When nothing arrives on `ackermann_cmd` for `cmd_timeout`, the node publishes `commands/motor/speed = 0` at 50 Hz until the next command. The servo is left as it is.
- Measured on a monotonic clock (`RCL_STEADY_TIME`), so a system clock jump does not affect it.
- Why: when the mux goes silent, `vesc_driver` does not resend the last command, and the motor keeps its setpoint until the VESC firmware timeout.

### `vesc/vesc_ackermann`: odometry from boot in `vesc_to_odom`
- File: `src/vesc_to_odom.cpp`, constructor.
- With `use_servo_cmd_to_calc_angular_velocity`, the wheels are taken as centred (`steering_angle_to_servo_offset`) until the first servo command arrives.
- Why: upstream published no `/odom` and no `odom -> base_link` TF before the car was first driven, so Nav2 and slam_toolbox waited forever after a restart.
