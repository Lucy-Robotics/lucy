# Developer guide - `so_arm101_urdf`

ROS 2 **Jazzy** description package for the **SO-ARM101** 6-DOF follower arm.
Bringup, the hardware plugin and the config pipeline live in [`modules/core/`](../../../core/README.md).

> **Physical SO-101:** follow [HARDWARE_SETUP.md](HARDWARE_SETUP.md) before Control Robot ON.
> Below: package maintainer detail (calibration apply semantics, regenerate).

## Architecture

The package ships the robot **definition** only (`config/robot_definition.yaml`, radians): boards,
actuators, pins, servo types, with no physical limits. Each arm's state and derived files live outside it
(see the [config generator README](../../../core/config_generator/README.md)):

| What | Where |
|------|-------|
| Active preset, the single source of truth (calibration, limits) | `~/.local/share/lucy/robots/so_arm101_urdf/hardware/active.yaml` |
| Named presets, backups | `~/.local/share/lucy/robots/so_arm101_urdf/hardware/{configs,backups}/` |
| ros2_control xacro, controllers, joint limits | `~/.cache/lucy/robots/so_arm101_urdf/generated/` |
| Gazebo plugin + bridge, its controllers and joint limits | `~/.cache/lucy/robots/so_arm101_urdf/gazebo/` |

Every launch seeds `active.yaml` from the definition when it is missing (or when the definition
changed), then regenerates `~/.cache/lucy` if `active.yaml` changed. `rm -r ~/.cache/lucy` is always safe.  
Architecture index: [`docs/architecture/README.md`](../../../../docs/architecture/README.md).
System schematic (do not duplicate here): [`docs/architecture/overview.md`](../../../../docs/architecture/overview.md).

---

## 1. Role of this package

| Concern | Lives in |
|---------|----------|
| Robot description (xacro, meshes, joint limits, collisions) | `description/` |
| ros2_control hardware interfaces (hardware, emulator) | generated in `~/.cache/lucy` |
| Gazebo physics | `gazebo/physics.xacro`, `gazebo/gazebo.yaml` (the plugin + bridge are generated in `~/.cache/lucy`) |
| Robot definition (board, actuators, encoder placeholders) | `config/robot_definition.yaml`; active: `~/.local/share/lucy/robots/so_arm101_urdf/hardware/active.yaml` |
| Controller parameters | generated in `~/.cache/lucy/robots/so_arm101_urdf/generated/` |
| RViz layout | `config/so_arm101_rviz.rviz` |
| Launches | `launch/` |

**Robot selection:** `robot_package:=so_arm101_urdf` or `LUCY_ROBOT_PACKAGE=so_arm101_urdf`.

Bringup and `lucy_config_pipeline` both read `config/control.launch.yaml` for the
entry xacro and base path (do not hardcode `inmoov.urdf.xacro`).

**Meshes:** the xacro names `meshes/stl/<part>.stl`, but only compressed GLBs are in the repo:
`meshes/stl/full/<part>.stl.glb` and `meshes/stl/light/<part>.stl.glb`. The control panel's 3D
viewer gets them from `/mesh/get` (`encoding=glb_base64`). RViz and the Gazebo backend show no
meshes for now.

---

## 2. Layout

```text
so_arm101_urdf/
├── package.xml / CMakeLists.txt
├── docs/
│   ├── DEVELOPER.md              # this file (technical)
│   └── HARDWARE_SETUP.md         # plug / calibrate / run checklist
├── launch/                 # control, joint_preview, rviz, rviz_standalone
├── config/
│   ├── control.launch.yaml
│   ├── robot_definition.yaml     # seeds active.yaml in ~/.local/share/lucy
│   ├── so_arm101_rviz.rviz
│   └── hardware/
│       ├── calibration_profile.yaml
│       └── urdf_limits_stock.yaml  # default URDF limits (joint_limits_file overrides)
├── description/
│   ├── urdf/robot.urdf.xacro
│   └── robot_description/
│       ├── urdf/properties.xacro
│       ├── urdf/robot_description.urdf.xacro
│       └── meshes/stl/{full,light}/   # 13 compressed GLBs per level
├── gazebo/                 # physics.xacro, gazebo.yaml: read by the Gazebo backend
├── scripts/apply_lerobot_calibration.py
└── test/                   # test_xacro_smoke.py, apply_lerobot_calibration/
```

---

## 3. Joints and hardware

| Joint | Typical URDF range (rad) | Servo |
|-------|--------------------------|-------|
| `Rotation` | ±1.92 | STS3215 |
| `Pitch` | ±1.75 | STS3215 |
| `Elbow` | −1.81 … 1.59 | STS3215 |
| `Wrist_Pitch` | ±1.66 | STS3215 |
| `Wrist_Roll` | ±2.79 | STS3215 |
| `Jaw` | −0.17 … 1.75 | STS3215 |

The xacro reads `lower`/`upper` from `config/hardware/urdf_limits_stock.yaml`, or from the
file given as `joint_limits_file:=`. A calibrated preset (wizard or
`apply_lerobot_calibration.py`) writes that arm's measured travel (joint space) to
`~/.cache/lucy/.../generated/joint_limits.yaml` (Gazebo: `gazebo/joint_limits.yaml` beside it), which
the stack passes in. Table values above are stock defaults.

Kinematics come from the calibrated `so101_new_calib.urdf` (SO-ARM100 / onshape-to-robot lineage).

**Lucy schema note:** `servo_type` must be `180` / `270` / `300` (PWM-family field; SO-ARM uses `'300'` as a stand-in). Actuators are `board_class: bus_servo_only` → firmware `modules/backends/hardware/firmwares/rp2040` (UART bus gated by YAML `HAS_BUS`). `physical_pin` is the STS3215 bus id. Optional board **`slave_address`** is the Modbus slave id on that board’s USB CDC (default `1`). `firmware.source_dir` is `modules/backends/hardware`; UF2 target is `lucy_so_arm`.

Gazebo: stock `gz_ros2_control/GazeboSimSystem` ignores Lucy firmware-space `offset_rad` / `servo_*_rad` params on the gazebo xacro; joint limits come from the URDF. Those params are emitted for consistency with the HI ros2_control xacro, not because Gazebo applies them today.

---

## 4. Joint-state feedback (blue dots)

On real hardware `/joint_states` carries measured positions: Feetech `Present_Position` →
`host-firmware` → SHM → `LucySystemHardware::read()`. The `type: encoder`
sensor rows in the YAML stay `enabled: false` and are not part of this path.

Mock loops commands back into SHM; Gazebo physics can lag.

---

## 5. Launch files

| Launch | Purpose |
|--------|---------|
| `joint_preview.launch.py` | RSP + JSP GUI + RViz (no HW) |
| `control.launch.py` | `lucy_control_supervisor` (RSP + CM + spawners; hardware or emulator). On the hardware backend, an uncalibrated arm starts RSP + bridge only, so the wizard can run |
| `rviz.launch.py` / `rviz_standalone.launch.py` | RViz only |

```bash
ros2 launch so_arm101_urdf joint_preview.launch.py
ros2 launch so_arm101_urdf control.launch.py use_mock_hardware:=true
# Hardware backend (under lucyd, not lucy_bringup): the package's `bridge: host` starts host-firmware
pixi run lucyctl -- start so_arm101_urdf.robot@so1 --arg so_arm101_urdf
```

---

## 6. Xacro entry

`description/urdf/robot.urdf.xacro`:

- Includes properties + body
- `ros2_control_dir:=` empty (default): bare description, no `<ros2_control>` (joint preview, tests)
- `ros2_control_dir:=<cache>`: includes `$(arg ros2_control_dir)/$(arg ros2_control_file)`
- Gazebo: the backend includes this entry without `ros2_control_dir`, then `gazebo/physics.xacro` and the generated `gazebo.xacro`
- Joint limits: `joint_limits_file:=` (default: the package's stock limits)

The launch files fill these in from `ensure_generated()`. Standalone expand:

```bash
# Bare description
ros2 run xacro xacro description/urdf/robot.urdf.xacro base_path:=$(pwd)/description
# With the generated ros2_control block. Fill generated/ once first (a Gazebo start does not):
#   ros2 launch lucy_bringup lucy.launch.py backend:=emulator robot_package:=so_arm101_urdf
GEN=~/.cache/lucy/robots/so_arm101_urdf/generated
ros2 run xacro xacro description/urdf/robot.urdf.xacro base_path:=$(pwd)/description \
  ros2_control_dir:=$GEN ros2_control_file:=so_arm101_ros2_control.xacro \
  joint_limits_file:=$GEN/joint_limits.yaml use_mock_hardware:=true
```

---

## 7. Desk bringup

Plug-in, LeRobot calibrate, apply, regenerate, and run steps:
[HARDWARE_SETUP.md](HARDWARE_SETUP.md).

## 8. Calibration

The control panel's wizard is the normal path (see [HARDWARE_SETUP.md](HARDWARE_SETUP.md)).
Its backend is `calibration_node` in `lucy_config_pipeline`, driven by
`config/hardware/calibration_profile.yaml`.

**Homing is required.** Most joints' travel crosses the encoder's 4095→0 wrap at raw
positions, which `limit_min <= limit_max` can't express. As in LeRobot, half-turn homing
writes `Homing_Offset = position - 2047` to EEPROM at the mid pose, moving the wrap half a
turn away. `offset` / `default` are therefore π (the homed centre, = URDF joint 0), not the
midpoint of the travel window. Lucy keeps its limits in software and leaves the servos'
own min and max open.

**A preset belongs to one arm's EEPROM.** Its `calibration:` block records the offsets and
the USB adapter. Boot compares them with the servos, so a recalibration elsewhere is caught.
The cache's `joint_limits.yaml` follows the active preset: its block's limits when present,
`urdf_limits_stock.yaml` otherwise.

`boards.*.serial_id` stays empty: it is the Pico flash id, and setting it triggers an MCU
build and flash. The adapter's serial lives in `calibration.adapter_serial`.

### Applying a LeRobot calibration

```bash
modules/robots/so_arm101_urdf/scripts/apply_lerobot_calibration.py \
  ~/.cache/huggingface/lerobot/calibration/robots/so_follower/<arm>.json
```

Writes a new preset (from `config/robot_definition.yaml`) to
`~/.local/share/lucy/robots/so_arm101_urdf/hardware/configs/` and copies it to `active.yaml`. The next
launch regenerates `~/.cache/lucy` from it. The package is not touched.
`--dry-run` reports without writing; `--config` patches another YAML in place; `--urdf`
patches a xacro with literal `<limit>` tags instead. The logic is in
`lucy_calibration.rules`, shared with the wizard.

Records match actuators by servo bus id (`physical_pin`), not by LeRobot joint name. An
unmatched record aborts before writes.

`direction` is left alone, as it also carries the URDF's sign; check it against the 3D view.
`drive_mode: 1` is reported rather than applied, and any other value is refused.

Regenerate afterwards (§9).

## 9. Regenerating configs

Nothing to do by hand: every launch (and the control-panel **VALIDATE → ACTIVATE → RELOAD**
pipeline) brings `~/.cache/lucy/robots/so_arm101_urdf/generated/` up to date with `active.yaml`.
A Gazebo start does the same for `gazebo/` beside it.
Nothing generated is committed in this package.

To render a preset somewhere else for inspection (from the repository root):

```bash
pixi run generate_config \
  --input ~/.local/share/lucy/robots/so_arm101_urdf/hardware/active.yaml \
  --urdf modules/robots/so_arm101_urdf/description/urdf/robot.urdf.xacro \
  --base-path modules/robots/so_arm101_urdf/description \
  --output-dir /tmp/so_arm101_gen \
  --targets all
```

---

## 10. Build and test

```bash
colcon build --symlink-install --packages-select so_arm101_urdf lucy_ros2_control_hardware
source install/setup.bash
colcon test --packages-select so_arm101_urdf --event-handlers console_direct+
```

No `package.xml` dependency on `lucy_ros2_control_hardware` (avoid cycles). Keep both
packages built in the same workspace for control launches.

---

## 11. Differences from InMoov

| | InMoov | SO-ARM101 |
|--|----------------|-----------|
| Form factor | Full humanoid | Single 6-DOF arm |
| Entry xacro | `inmoov.urdf.xacro` | `robot.urdf.xacro` |
| Meshes (GLB, converted from) | Collada DAE | STL |
| Servos | PWM hobby | STS3215 bus (schema still PWM-typed) |
| Controllers | left/right arm + torso_head | `so_arm_controller` |
| Encoders | None | Bus feedback (`Present_Position`); YAML encoder rows unused |

---

## 12. Future work

- Leader → follower teleoperation bridge
- Dual-arm (leader + follower) configs
