# Developer guide - `reachy_mini_so101_humanoid_urdf`

ROS 2 **Jazzy** description package for the **Reachy Humanoid**: a Reachy Mini torso and head on two SO101 arms and two SO101 legs (first used as the yoga-coach demo robot).

## 1. Model origin

`description/robot_description/urdf/robot_description.urdf.xacro` is generated from the `reachy_yoga.urdf` design model,
composed from Reachy Mini's `robot_no_collision.urdf` and SO101's `so101_new_calib.urdf` (origins, axes and limits unchanged).
Lucy changes:

- The virtual `floating_*` posing chain is one fixed `body_mount` joint at the standing height (0.4794 m).
- The Stewart platform joints (`stewart_*`, `passive_*`) are fixed at 0, so the head does not move yet.
- Meshes resolve through `${mesh_root}` (`file://` + `base_path`).

Gazebo pins `base_link` to the world; the robot cannot balance.

## 2. Joints

| Joints | Moves | Controller |
|--------|-------|------------|
| `yaw_body`, `left_antenna`, `right_antenna` | Body yaw, antennas | `body_controller` |
| `{l,r}_arm_{shoulder_pan,shoulder_lift,elbow_flex,wrist_flex,wrist_roll}` | Arms (SO101) | `arms_controller` |
| `{l,r}_leg_{shoulder_pan,shoulder_lift,elbow_flex,wrist_flex,wrist_roll}` | Legs (SO101: hip yaw, hip pitch, knee, ankle pitch, ankle roll) | `legs_controller` |

## 3. Hardware status

`config/robot_definition.yaml` declares three placeholder RP2040 boards (`rp2040_body`, `rp2040_arms`,
`rp2040_legs`) with every actuator **`enabled: false`** and servo windows sized to the URDF ranges.
Mock hardware and Gazebo work.

## 4. Generated files

Nothing generated is committed. At launch, Lucy seeds
`~/.local/share/lucy/robots/reachy_mini_so101_humanoid_urdf/hardware/active.yaml` from `config/robot_definition.yaml`
and generates the ros2_control xacro, `controllers.yaml` and the Gazebo files into
`~/.cache/lucy/robots/reachy_mini_so101_humanoid_urdf/generated/`.

## 5. Launches

```bash
ros2 launch reachy_mini_so101_humanoid_urdf joint_preview.launch.py            # sliders + RViz, no control stack
ros2 launch lucy_bringup lucy.launch.py robot_package:=reachy_mini_so101_humanoid_urdf
ros2 launch lucy_bringup lucy.launch.py robot_package:=reachy_mini_so101_humanoid_urdf gazebo:=true headless:=true
```
