# Developer guide - `zeroth_bridge_urdf`

ROS 2 **Jazzy** description package for the **Zeroth BRIDGE** 21-DoF humanoid.
Bringup, hardware plugin and config pipeline live in [`modules/core/`](../../../core/README.md).

## 1. Source model

Zeroth publishes no URDF, only Creo CAD and a full-body STEP
([Robot-Hub releases](https://github.com/Zeroth-OpenBridge/OpenBridge-Robot-Hub/releases)).
`description/robot_description/urdf/robot_description.urdf.xacro` is hand-written:

| Value | Source |
|-------|--------|
| Joint names, order, limits | Robot-Hub README joint table (#1-21) |
| Effort / velocity limits | Robot-Hub table (peak torque, peak speed) |
| Heights (hip 50 cm, shoulder 73 cm, overall 85 cm), shoulder width 13 cm | openbridge README |
| Link shapes, masses (12.5 kg total), axis signs | Estimated, unverified |

Axis signs follow x forward, z up: negative shoulder/hip pitch raises the limb forward,
positive knee pitch flexes, right shoulder/hip roll is negative outward.
Check them against the STEP before any real-robot use.

## 2. Actuators (BRIDGE paper, Table 3)

All joints use a 36:1 reduction and 120 rpm rated speed.

| Class | Joints | Rated / peak torque (N·m) | Peak speed (rpm) |
|-------|--------|---------------------------|------------------|
| 10 N·m | shoulder pitch/roll/yaw, elbow pitch | 3.75 / 10 | 235 |
| 25 N·m | waist yaw, hip roll/yaw, ankle (parallel linkage) | 7 / 25 | 174 |
| 55 N·m | hip pitch, knee pitch | 15 / 55 | 174 |

Thermal limits, motor voltage and battery specs are not published, so these motors have
no `motor:` entry in the shared catalogue yet. The battery bus is 48 V (Robot-Hub
electrical topology).

The ankle is a parallel linkage on the robot; this URDF exposes it as serial pitch/roll,
like the Robot-Hub joint table.

## 3. Joints and boards

| Board | Controller | Joints |
|-------|------------|--------|
| `linux_left_leg` / `linux_right_leg` | `*_leg_controller` | hip pitch/roll/yaw, knee pitch, ankle pitch/roll |
| `linux_waist` | `waist_controller` | waist yaw |
| `linux_left_arm` / `linux_right_arm` | `*_arm_controller` | shoulder pitch/roll/yaw, elbow pitch |

Boards mirror the robot's one CAN bus per limb. `servo_type: '300'` and
`board_class: bus_servo_only` are schema stand-ins; only mock hardware is supported.

## 4. Generated files

Nothing generated is committed. At launch, Lucy seeds
`~/.local/share/lucy/robots/zeroth_bridge_urdf/hardware/active.yaml` from `config/robot_definition.yaml`
and generates the ros2_control xacro and `controllers.yaml` into
`~/.cache/lucy/robots/zeroth_bridge_urdf/generated/`.

## 5. Run

```bash
ros2 launch zeroth_bridge_urdf joint_preview.launch.py
ros2 launch zeroth_bridge_urdf control.launch.py use_mock_hardware:=true
```
