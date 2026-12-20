# Hardware mapping (YAML)

The active hardware preset (`~/.local/share/lucy/robots/inmoov_i2_urdf/hardware/active.yaml`) is the **single source of truth** for Lucy hardware: RP2040 boards, actuators, and finger pressure sensors. The **`lucy_config_generator`** package ([`modules/core/config_generator`](../../../core/config_generator/README.md)) reads this file and emits firmware C, `inmoov_ros2_control.xacro`, `controllers.yaml` and the Gazebo files into `~/.cache/lucy/robots/inmoov_i2_urdf/` (safe to delete: launches regenerate it). This package never gets written to: its `config/robot_definition.yaml` seeds the hardware directory on first start, and again, without merging, when the definition changes. The directory, its overrides and how to start over are in the [config pipeline README](../../../core/config_pipeline/README.md).

For the i2 boards and wiring, see [inmoov_i2.md](inmoov_i2.md).

## Layout

Under `~/.local/share/lucy/robots/<package>/hardware/`:

| Path | Role |
|------|------|
| `active.yaml` | Active mapping used for generation and validation |
| `active.yaml` → `definition:` | `{ package, hash }` of the robot definition it was seeded from |
| `active.yaml` → `meta:` | `{ name, activated_at }` for the active slot; optional `{ flashed_name, flashed_at }` after a successful pipeline flash |
| `configs/*.yaml` | Named presets (`default.yaml` follows this package's `config/robot_definition.yaml`) |
| `backups/` | Automatic backups before activation |

## Top-level keys

- **`version`**: schema version (integer, currently `1`).
- **`robot_name`**: logical name (e.g. `inmoov`).
- **`passive_urdf_joints`** / **`ignore_urdf_joints`** *(optional)*: string lists merged together; URDF joints named here are **excluded** from the pipeline **“not mapped to any actuator”** cross-check warning. **Synonyms** (same validation rules): `urdf_passive`, `urdf_passive_joints`, `urdf_ignore`, `urdf_ignore_joints`. Cross-check matches **`actuators[].urdf_joint`** against the URDF (not actuator **`id`**). Does **not** remove joints from the URDF or generation elsewhere; it only suppresses that informational warning on save.
  - The control panel **Configuration** page also treats `passive_urdf_joints` as the **assignable pool** for new actuators: the **JOINT** dropdown lists every passive entry minus anything in `ignore_urdf_joints` and minus joints already mapped to another actuator. Picking a joint **removes** it from `passive_urdf_joints`; deleting an actuator (or clearing its joint) **re-adds** the freed joint (`appendPassiveUrdfJointIfUnassigned`), so the two lists stay in sync as the operator edits.
- **`firmware`**: `source_dir`: path relative to `modules/` (for example `backends/hardware`); `build_dir`: path relative to `source_dir` (for example `build/firmware`).
- **`controller_manager`**: e.g. `update_rate`.
- **`boards`**: ordered map of board id → `serial_id` (optional USB serial for `picotool --ser`, alphanumeric or empty), **`board_class`** (`internal_servo_only` \| `internal_servo_i2c_pwm`), **`internal_servo_slots`** (max valid `physical_pin` for actuators on that board), firmware target, compile definition, micro-ROS actuator/sensor topics, and `controller` (`name`, `type`). **Order** of keys is the order of generated ros2_control blocks and controller sections. **Board id** is also the firmware C basename: `config_<board_id>.c`. **No `/dev/ttyACM*`** here: serial devices are launch-time (`lucy_bringup` args), not committed hardware truth.
- **`actuators`**: list of actuators with `urdf_joint` (must match URDF), `board`, `virtual_pin` (contiguous per board, used for firmware ordering and for `JointState.position` indices on that board’s actuator topic), `physical_pin` (**1..`boards.<id>.internal_servo_slots`**: the `N` in `INTERNAL_SERVO_N` emitted in firmware C, not GPIO index and not “+1” from another convention), `servo_type`, calibration (`offset_deg`, `direction`, `scale`), limits, `enabled` (if `false`, the row is still listed in generated `ros2_control` and trajectory controllers, but omitted from firmware C so the servo is not driven on the Pico).
- **`sensors`**: finger pressure sensors; `associated_actuator` references an actuator `id`.

## Buses: boards with an I2C expander (optional)

A board may list `buses` in order instead of a bare `internal_servo_slots`. Each bus owns consecutive channels numbered from 1 inside the bus:

```yaml
boards:
  rp2040_torso_head:
    buses:
      - { id: internal, kind: internal_pwm, channels: 18 }          # Servo2040 pads
      - { id: pca0, kind: i2c_pca9685, address: 0x40, frequency_hz: 50 }
actuators:
  - { id: head_jaw, board: rp2040_torso_head, bus: pca0, channel: 7, ... }
```

- `kind: internal_pwm` has 1..18 channels. `kind: i2c_pca9685` has 16, an `address` in 0x40..0x7F (default 0x40) and `frequency_hz` 24..1526 (default 50). Optional `sda` / `scl` GPIO numbers override the board's I2C pins.
- `physical_pin` stays the board-wide index (buses laid end to end, in order) and `internal_servo_slots` the sum of the channels. Both are derived when `buses` / `bus` + `channel` are given, and must agree when you also write them, so files without `buses` keep working.
- Validation rejects an unknown bus or channel, two PCA9685 on one address, and two enabled actuators on the same channel. The code is `lucy_config_generator.buses`.
- A board with `buses` gets a Rust table file `config_<board_id>.rs` instead of the C one: `JOINTS_CONFIG` for every actuator, `PWM_SERVOS`, `PCA_BUSES` and `PCA_SERVOS` for the enabled ones only, so a disabled servo is never driven. Servo pulses default to 500..2500 us, overridable per actuator with `pulse_min_us` and `pulse_max_us`. The Servo2040 I2C pins default to GPIO 20 and 21 (check them against the board schematic before the first flash).

### Building a Servo2040 board

`pixi run firmware-build-servo2040 <board_id>` generates the tables of that board from `active.yaml`, builds the rp2040 firmware with the `servo2040` feature and writes `firmwares/rp2040/target/lucy/<board_id>.uf2`. It never flashes: hold BOOTSEL while plugging the board in and copy the file to the `RPI-RP2` drive. The board's `serial_id` becomes its USB serial number, which `mcu-bridge` uses to tell the three boards apart.

- The firmware drives internal pads 1 to 16 (GPIO 0 to 15) with hardware PWM. Pads 17 and 18 (GPIO 16 and 17) share PWM slices with pads 1 and 2 and are not driven yet, so no row uses them. On the torso board the 15 expression servos (eyelids, cheeks, lip, eyebrows, forehead, then the four eyes) are on the PCA9685 `pca0`, channels 1 to 15: 1 to 11 in the order of the old pins 17 to 27, then `head_eye_right_y`, `head_eye_right_x`, `head_eye_left_y`, `head_eye_left_x` on 12 to 15; check each against the wiring before enabling it.
- At most one PCA9685 per board, on the Servo2040 I2C pins (GPIO 20 and 21). The chip is connected at runtime and retried every second; nothing is driven on it until it answers.
- Servo positions are open loop: `joint_states` echo the commanded angle.
- The board sends a hello frame every second (PWM channels, I2C channels, sensor inputs) and a telemetry frame every 100 ms (six sensor inputs in volts, supply voltage, current, core temperature). `mcu-bridge` prints them in its log, the hello on change and the telemetry every 5 s. The bridge also writes the latest telemetry into the board's shared memory (NaN while the board is silent), and the generated ros2_control block exports it as the sensor `<board_id>_sensors` with the state interfaces `input_0` to `input_5` (volts), `voltage`, `current` and `temperature`. `joint_state_broadcaster` publishes it on `/dynamic_joint_states`; the sensor names are in its `extra_joints`.
- The sensor scale factors (3.3 V reference, divider and shunt gain) come from the Servo2040 documentation, not from a measurement: compare the logged supply voltage and current with a meter before trusting them.

## Hardware angle limits (`servo_*_deg`)

`servo_min_deg`, `servo_max_deg`, and `servo_default_deg` are **servo-frame degrees**: the angle the motor actually sees, before any URDF visualization convention. They bound electrical/mechanical travel in firmware and in **LucySystemHardware** after the URDF→servo mapping.

They are **not** the same as the LCP slider’s joint-space meaning unless `offset_deg = 0`, `direction = ±1`, and `scale = 1`. The control panel slider is labeled in **servo degrees**; trajectory commands on the wire stay in **URDF radians**.

## URDF `<limit>` (joint-space envelope)

Each `urdf_joint` has `<limit lower="…" upper="…"/>` in the URDF (radians). **`lucy_config_generator`** copies those onto each actuated joint’s ros2_control position **command_interface** as `<param name="min">` / `<param name="max">` in the generated `inmoov_ros2_control.xacro` (`~/.cache/lucy`). **LucySystemHardware** (hardware backend and emulator) clamps `hw_commands_` to that envelope before converting to actuator degrees, so MoveIt, teleop, CLI, and the LCP can command past the URDF wall in the UI but the stack stops at the realized angle. `/joint_states` reports the clamped joint position.

**Gazebo** uses stock **`gz_ros2_control/GazeboSimSystem`**, which does **not** apply those `min`/`max` params in `write()`: only **LucySystemHardware** enforces the ros2_control URDF envelope today. Gazebo may still respect joint limits from the spawned model/physics depending on how the world is built; that is separate from ros2_control clamping. After changing generated limits for the hardware backend or the emulator, reload the control stack; for Gazebo topology changes, **restart Gazebo** so `gz_ros2_control` reloads the URDF.

The emulator uses **`lucy_ros2_control/LucySystemHardware`** with `publish_actuators:=false` so URDF limits are enforced the same way as on real hardware, without micro-ROS topics.

## `offset_deg`, `direction`, and `scale` (URDF command ↔ servo)

Symmetric mapping (used by **LucySystemHardware**, firmware, and the LCP):

```text
joint_deg = (servo_deg - offset_deg) * direction * scale
servo_deg = joint_deg / (direction * scale) + offset_deg
joint_rad = deg_to_rad(joint_deg)
```

- **`direction`**: `+1` or `-1` if the horn is mounted opposite the positive URDF axis.
- **`scale`**: ratio between a change in **commanded joint angle** and **servo angle** when the linkage is not 1:1.
- **`offset_deg`**: shift so URDF “zero” matches the real neutral assembly (e.g. `offset_deg: 90` with a 0–180° servo maps URDF 0° to servo 90°).

These are **calibration between ros2_control / URDF joint commands and the servo command**, not an RViz-only layer. Generated ros2_control params are the source of truth for the plugin and for the panel’s publish/subscribe conversion.

## Shoulder Y joints

`left_shoulder_y_link_joint` and `right_shoulder_y_link_joint` are **torso** joints (servos on `rp2040_torso_head`). Legacy URDF names still say “shoulder”; the YAML assigns them to the torso board so generated ros2_control and firmware stay consistent.

Older InMoov-style actuator tables often name torso PCA pins **5** and **6** as `left_shoulder_pitch_joint` / `right_shoulder_pitch_joint` (legacy naming). This repository’s YAML maps those **same pins** to URDF **`left_shoulder_y_link_joint` / `right_shoulder_y_link_joint`** (Lucy wiring / model).

## Head and expression actuators

The i2 head and expression servos (eyelids, cheeks, brows, forehead, upper lip) have rows in `active.yaml` like every other joint, disabled until they are calibrated on the robot.

The seeded rest angle (`default` and `offset`) and `servo_type` of the torso, head and expression rows:

| Joints (physical pins) | Rest | `servo_type` |
|------|------|------|
| `left_shoulder_y_torso` (5), `right_shoulder_y_torso` (6) | 0° | `270` |
| `torso_stom_mid` (7) | 135° | `270` |
| `torso_stom_top` (8) | 90° | `270` |
| `head_rot` (9), `head_neck` (11) | 90° | `270` |
| `head_neck_roll` (10) | 90° | `300` |
| `head_jaw` (12) | 0° | `300` |
| 4 eye servos (PCA9685 channels 12 to 15) | 90° | `180` |
| expression servos (PCA9685 channels 1 to 11), except `head_upper_lip` | 90° | `180` |
| `head_upper_lip` (21) | 0° | `180` |

The pins, the 270/300 types and the torso and neck angles come from the measured thais_urdf build of the same robot, with the `head_neck_roll` and `head_neck` types swapped as the robot's owner corrected them. The expression rows (17 to 27) are not measured: 90° rest and type `180` were set by the robot's owner, and they stay disabled until each one is tested on the robot.

## SIMULATION ONLY (control panel)

With **SIMULATION ONLY** enabled in the activate workflow, `lucy_config_generator` emits:

- One `<ros2_control>` block per board (`gz_ros2_control/GazeboSimSystem` when `use_gazebo_sim:=true`, otherwise `lucy_ros2_control/LucySystemHardware` with `publish_actuators:=false` for the emulator). URDF `min`/`max` on the command interface are enforced by **LucySystemHardware** only (hardware backend and emulator), not by the stock Gazebo plugin.
- `controllers.yaml` with `joint_state_broadcaster` + a single `lucy_sim_controller` listing every actuator `urdf_joint`.

After generation, `lucy_config_pipeline` calls **`/lucy_control/restart`** so the running stack reloads without a full `lucy.launch.py` restart. Structural joint changes still require that restart (ROS 2 does not hot-swap URDF hardware topology).

## Editing

1. Edit a preset from the control panel, or `hardware/active.yaml` (or a copy under `configs/`) directly.
2. Run validation (`colcon test --packages-select inmoov_i2_urdf`) and the generator when implemented.
3. To change this package's definition, edit `config/robot_definition.yaml`. Nothing generated is committed; the next launch reseeds `active.yaml` and regenerates `~/.cache/lucy`.
