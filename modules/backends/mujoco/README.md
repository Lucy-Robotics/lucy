# MuJoCo backend

Simulates the servos of a robot with physics, where the host firmware drives the real ones:

```text
controllers -> LucySystemHardware -> shared memory -> lucy_mujoco (or lucy_host, lucy_mcu_bridge)
```

The controllers, the web API and the panel are therefore the same as with the real robot: torque
switch, effort, link state and servo angles included.

```bash
lucy add mujoco
LUCY_ROBOT_PACKAGE=so_arm101_urdf pixi run mujoco            # with the MuJoCo window
LUCY_ROBOT_PACKAGE=so_arm101_urdf pixi run mujoco-headless
```

The model is built at launch from the robot's URDF, the one the other backends use. Each joint
gets the STS3215 servo of the [SO-101 model of its makers](https://github.com/TheRobotStudio/SO-ARM100/blob/main/Simulation/SO101/so101_new_calib.xml)
(Apache-2.0).

Limits:

- Simulated time follows the wall clock, as the controllers do; there is no `/clock`.
- The speed and acceleration commands of the controllers are ignored, only the position is used.
- Every joint gets the same servo, so robots with other servos (InMoov) are only approximated.
