# teleop_leader: leader-arm teleoperation

The robot follows a SO-101 leader arm plugged in by USB, as in LeRobot.

It works like LeRobot's `lerobot-teleoperate --teleop.type=so101_leader`, with every backend:
hardware, Gazebo and the emulator.

## Run

Core starts the `leader` node whenever this addon is installed. It reads the leader and
publishes its pose. It **cannot move the robot by itself**: it makes no control request and
commands no controller (`ros/test/test_cannot_move_the_robot.py` checks it). While following, it
sends its targets to `lucy_api`, which forwards them only for the client in control.

1. In the control panel press **LEADER** on the command rail: a window shows the leader in 3D,
   and its title says what is missing (leader not found, leader not calibrated).
2. Turn **Control Robot ON** with the window open: the panel delegates its control to the
   node through `lucy_api`, and the robot follows the leader, slowly for the first seconds so
   it never jumps to a pose the leader took meanwhile. Turning Control Robot off, closing the
   window or closing the panel stops it.

The node opens the leader's USB port only while the window is open. There is no port to
configure: it takes the SO-101 adapter (VID `1a86`, PID `55d3`) that Lucy does not know as the
follower (`adapter_bindings.yaml`); with several unknown arms it waits instead of guessing. It
turns the leader's torque off. The arm is read by `leader-firmware <USB serial>`, built from the
follower's Feetech driver.

The leader is read 120 times per second while the robot is controlled at 60 Hz. **Fast**, in the
window's title, restarts the control at 100 Hz and reads the leader 500 times per second: the arm
follows about 10 ms sooner, for about twice the processor use. It can only be switched with
**Control Robot OFF**, and is kept for this robot. It is hidden on a robot with a single control rate.

ROS API: `/lucy/teleop_leader/enable` and `/lucy/teleop_leader/follow` (`std_srvs/SetBool`),
`/lucy/teleop_leader/status` (`std_msgs/String`, JSON, latched), `/lucy/teleop_leader/joints`
(`sensor_msgs/JointState`) and `/lucy/teleop_leader/targets` (`trajectory_msgs/JointTrajectory`,
read by `lucy_api` only).

## Calibration

The leader needs LeRobot's half-turn homing in its servos' EEPROM, once:

```bash
lerobot-calibrate --teleop.type=so101_leader --teleop.port=<port> --teleop.id=<name>
```

The pose held during that calibration reads as tick 2048 and maps to URDF zero, as on the
follower (`lucy_calibration.rules.ticks`). Joints map angle to angle, the gripper trigger
included, and the follower's own limits clamp the result.

The node refuses to follow, and the window names the joint, when a servo is not read, when its
stored range is missing, factory or shorter than `min_span` in `calibration_profile.yaml`, or
when it reads a position clearly outside that range.
