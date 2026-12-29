# lucy_teleop: leader-arm teleoperation

The robot follows a SO-101 **leader arm** plugged in by USB, as with LeRobot's
`lerobot-teleoperate --teleop.type=so101_leader`. It works with every backend: hardware,
Gazebo and the mock backend.

## Run

Core starts the `leader` node whenever this addon is installed. It reads the leader and
publishes its pose; it **cannot move the robot** (no control request, no trajectory:
`test/test_cannot_move_the_robot.py` checks it).

1. In the control panel press **LEADER** on the command rail: a window shows the leader in 3D,
   and its title says what is missing (leader not found, leader not calibrated).
2. Turn **Control Robot ON**, then press **Follow**: the panel sends the leader's pose to the
   robot, like any pose it sends. Turning Control Robot off, or closing the window, stops it.

The node opens the leader's USB port only while the window is open. There is no port to
configure: it takes the SO-101 adapter (VID `1a86`, PID `55d3`) that Lucy does not know as the
follower (`adapter_bindings.yaml`); with several unknown arms it waits instead of guessing. It
turns the leader's torque off.

ROS API: `/lucy/teleop_leader/enable` (`std_srvs/SetBool`), `/lucy/teleop_leader/status`
(`std_msgs/String`, JSON, latched) and `/lucy/teleop_leader/joints` (`sensor_msgs/JointState`).

## Calibration

The leader needs LeRobot's half-turn homing in its servos' EEPROM, once: press **Calibrate** in
the LEADER window, with Lucy on the Hardware backend. An arm already calibrated with
`lerobot-calibrate` works as it is.

The pose held during that calibration reads as tick 2048 and maps to URDF zero, as on the
follower (`lucy_calibration.rules.ticks`). Joints map angle to angle, the gripper trigger
included, and the follower's own limits clamp the result.
