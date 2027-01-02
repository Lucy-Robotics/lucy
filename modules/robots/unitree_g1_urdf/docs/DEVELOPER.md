# Developer guide - `unitree_g1_urdf`

ROS 2 **Jazzy** description package for the **Unitree G1** 29-DoF humanoid.
Bringup, hardware plugin and config pipeline live in [`modules/core/`](../../../core/README.md).

## 1. Source model

`description/robot_description/urdf/robot_description.urdf.xacro` is
[`g1_29dof_rev_1_0.urdf`](https://github.com/unitreerobotics/unitree_ros/blob/master/robots/g1_description/g1_29dof_rev_1_0.urdf)
(`mode_machine` 5) with mesh paths rewritten to `${mesh_dir}` and the MuJoCo block removed.
The `<dynamics>` of each joint, absent from that file, are the damping and friction Unitree gives its motors in
[`g1_29dof.xml`](https://github.com/unitreerobotics/unitree_mujoco/blob/main/unitree_robots/g1/g1_29dof.xml) (BSD 3-Clause).
Every 29-DoF variant in that folder (mode 11-18) uses the same joint names, so another
variant only needs its URDF body and meshes swapped in.

## 2. Layout

| Concern | Lives in |
|---------|----------|
| Description (xacro, 35 meshes as GLBs) | `description/robot_description/` |
| ros2_control, controllers, Gazebo plugin (generated) | `~/.cache/lucy/robots/unitree_g1_urdf/` |
| Gazebo base joint and camera, links that do not collide | `gazebo/` |
| Stand the robot hangs from in MuJoCo | `mujoco/scene.xml` |
| Robot definition | `config/robot_definition.yaml` |
| RViz layout | `config/g1_rviz.rviz` |

## 3. Joints and boards

| Board | Controller | Joints |
|-------|------------|--------|
| `linux_left_leg` / `linux_right_leg` | `*_leg_controller` | hip pitch/roll/yaw, knee, ankle pitch/roll |
| `linux_waist` | `waist_controller` | waist yaw/roll/pitch |
| `linux_left_arm` / `linux_right_arm` | `*_arm_controller` | shoulder pitch/roll/yaw, elbow, wrist roll/pitch/yaw |

Actuator limits equal the URDF limits in joint space (`offset: 0`, `default: 0`).
`servo_type: '300'` and `board_class: bus_servo_only` are schema stand-ins: the G1
motors are driven by Unitree's onboard controller, not Lucy firmware. Boards use the
`linux_` prefix with empty `serial_id`, so the pipeline never builds or flashes an MCU.

## 4. Launches

```bash
ros2 launch unitree_g1_urdf joint_preview.launch.py
pixi run lucyctl -- start lucy.emulator@unitree_g1_urdf
pixi run lucyctl -- start lucy.simulation@unitree_g1_urdf
pixi run lucyctl -- start lucy.mujoco@unitree_g1_urdf
```

Simulation only: the hardware backend needs a Unitree SDK2 (DDS `rt/lowcmd` / `rt/lowstate`) bridge.

`robot.urdf.xacro` roots the model at `base_link` on the floor, with `pelvis` 0.793 m above it
(feet on the ground in the zero pose). Gazebo fixes `base_link` 0.1 m above the floor: the
robot does not fall without a balance controller, and the feet never jam on the floor.
In MuJoCo nothing holds `base_link`: two straps hang the torso from the stand of `mujoco/scene.xml`, the
feet 0.1 m above the floor. The joints hang without power until you take control, and a limb that
moves fast makes the robot swing. The `damping` of the free joint in that file calms the swing.

## 5. Generated files

Nothing generated is committed. At launch, Lucy seeds
`~/.local/share/lucy/robots/unitree_g1_urdf/hardware/active.yaml` from `config/robot_definition.yaml`
and each backend generates its ros2_control xacro and `controllers.yaml` into
`~/.cache/lucy/robots/unitree_g1_urdf/<backend>/` (MuJoCo shares the `hardware` one).

## 6. Build and test

```bash
colcon build --symlink-install --packages-select unitree_g1_urdf
colcon test --packages-select unitree_g1_urdf --event-handlers console_direct+
```
