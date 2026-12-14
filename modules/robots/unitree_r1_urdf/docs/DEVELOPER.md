# Developer guide - `unitree_r1_urdf`

ROS 2 **Jazzy** description package for the **Unitree R1** 26-DoF humanoid.
Bringup, hardware plugin and config pipeline live in [`modules/core/`](../../../core/README.md).

## 1. Source model

`description/robot_description/urdf/robot_description.urdf.xacro` is
[`R1.urdf`](https://github.com/unitreerobotics/unitree_ros/blob/master/robots/r1_description/R1.urdf)
with mesh paths rewritten to `${mesh_dir}` and the MuJoCo block removed.
The ankle linkage rods (`*_ankle_A/B_*`) are fixed joints in the source and stay fixed here.

## 2. Layout

| Concern | Lives in |
|---------|----------|
| Description (xacro, 43 meshes as GLBs) | `description/robot_description/` |
| ros2_control, controllers, Gazebo plugin (generated) | `~/.cache/lucy/robots/unitree_r1_urdf/generated/` |
| Gazebo physics | `description/gazebo/` |
| Robot definition | `config/robot_definition.yaml` |
| RViz layout | `config/r1_rviz.rviz` |

## 3. Joints and boards

| Board | Controller | Joints |
|-------|------------|--------|
| `linux_left_leg` / `linux_right_leg` | `*_leg_controller` | hip pitch/roll/yaw, knee, ankle pitch/roll |
| `linux_waist` | `waist_controller` | waist roll/yaw |
| `linux_left_arm` / `linux_right_arm` | `*_arm_controller` | shoulder pitch/roll/yaw, elbow, wrist roll |
| `linux_head` | `head_controller` | head pitch/yaw |

Actuator limits equal the URDF limits in joint space (`offset: 0`, `default: 0`).
`servo_type: '300'` and `board_class: bus_servo_only` are schema stand-ins: the R1
motors are driven by Unitree's onboard controller, not Lucy firmware. Boards use the
`linux_` prefix with empty `serial_id`, so the pipeline never builds or flashes an MCU.

## 4. Launches

```bash
ros2 launch unitree_r1_urdf joint_preview.launch.py
ros2 launch unitree_r1_urdf control.launch.py use_mock_hardware:=true
LUCY_ROBOT_PACKAGE=unitree_r1_urdf pixi run core -- backend:=emulator
LUCY_ROBOT_PACKAGE=unitree_r1_urdf pixi run gazebo
```

`backend:=hardware` is not supported: it needs a Unitree SDK2 (DDS `rt/lowcmd` / `rt/lowstate`)
hardware bridge.

`robot.urdf.xacro` roots the model at `base_link` on the floor, with `pelvis_link` 0.741 m above it
(feet on the ground in the zero pose). Gazebo fixes `base_link` to the world so the robot
does not fall without a balance controller.

## 5. Generated files

Nothing generated is committed. At launch, Lucy seeds
`~/.local/share/lucy/robots/unitree_r1_urdf/hardware/active.yaml` from `config/robot_definition.yaml`
and generates the ros2_control xacro, `controllers.yaml` and the Gazebo files into
`~/.cache/lucy/robots/unitree_r1_urdf/generated/`.

## 6. Build and test

```bash
colcon build --symlink-install --packages-select unitree_r1_urdf
colcon test --packages-select unitree_r1_urdf --event-handlers console_direct+
```
