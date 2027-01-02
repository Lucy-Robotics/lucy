# MuJoCo backend

Simulates the servos of a robot with physics, where the host firmware drives the real ones:

```text
controllers -> LucySystemHardware -> shared memory -> lucy_mujoco (or lucy_host, lucy_mcu_bridge)
```

The controllers, the web API and the panel are therefore the same as with the real robot: torque
switch, effort, link state and servo angles included.

```bash
lucy add mujoco
```

Then pick **MuJoCo** in the Backend section of the TUI or in the panel. For a run without the
window, create the file `.lucy/headless` first.

The model is built at each start from the robot's URDF, the one the other backends use. Each joint
uses the actuator model its robot package declares, else the limits of its URDF.
Two links that both set `self_collide` to false in `gazebo/physics.xacro` of the robot do not collide,
as in Gazebo.
The driver of the servo describes that model: without it, the simulation warns and uses the URDF
limits too.

A robot needs nothing written for MuJoCo. At each start, the log of `mujoco.sim@` names what it lacks:
meshes, collision shapes, masses or motors.

Its base is fixed to the world, unless its package has a `mujoco/scene.xml`, as the Unitree G1 does for
the stand it hangs from. A body of that file named as a link of the robot gives it its joints and its
sites: a free joint on the base lets it move, and a tendon ties a site to another. The pose of a free
base goes out on `/odom`, which the 3D view follows.

Limits:

- Simulated time follows the wall clock, as the controllers do; there is no `/clock`.
- The speed and acceleration commands of the controllers are ignored, only the position is used.
- The servos report a torque, a current and a load, but no temperature: nothing simulates it.
- Meshes are STL, OBJ or `.dae` files, the last ones exported as triangles.
