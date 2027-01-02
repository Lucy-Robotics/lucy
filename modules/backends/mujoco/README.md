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

A robot can declare boxes to grab with `lucy_object`, as the SO-ARM101 does with a cube. They show in
the window of MuJoCo and in the 3D view of the panel. With `lucy_start_pose`, its joints start at the
angles it gives, such as around the cube, each kept within the limits of its joint.
**Reset**, in the panel, sends the joints back there and puts the boxes back in place. An arm that a
box blocks on the way jumps there. Only that exact pose does it: an arm driven close to it leaves the
boxes where they are.

In the window, the key 3 shows the shapes that collide.

A robot needs nothing written for MuJoCo. At each start, the log of `mujoco.sim@` names what it lacks:
meshes, collision shapes, masses or motors.

Limits:

- Simulated time follows the wall clock, as the controllers do; there is no `/clock`.
- The speed command limits the servos whose driver gives their `goal_speed`, such as the STS3215. The
  others ignore it, and all ignore the acceleration command.
- The servos report a torque, a current and a load, but no temperature: nothing simulates it.
- Meshes are STL, OBJ or `.dae` files, the last ones exported as triangles.
