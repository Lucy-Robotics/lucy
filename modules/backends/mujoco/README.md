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

`lucy-tui` and the panel start it without a window, as `lucy.mujoco@<robot>`.

The model is built at launch from the robot's URDF, the one the other backends use. Each joint
uses the actuator model its robot package declares, else the limits of its URDF.
The driver of the servo describes that model: without it, the simulation warns and uses the URDF
limits too.

Limits:

- Simulated time follows the wall clock, as the controllers do; there is no `/clock`.
- The speed and acceleration commands of the controllers are ignored, only the position is used.
- MuJoCo reads STL and OBJ meshes: a robot with `.dae` ones (`inmoov_urdf`) does not load.
