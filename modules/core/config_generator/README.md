# lucy_config_generator

> Package charts: [`docs/core/architecture/pipeline_shm.md`](../../../docs/core/architecture/pipeline_shm.md).  
> System overview: [`docs/architecture/overview.md`](../../../docs/architecture/overview.md).

Python tool that reads the hardware mapping YAML (`config/hardware/active.yaml`) and generates:

1. **Firmware**: per-board firmware config for [modules/backends/hardware](../../backends/hardware/). Actuator angles are **radians** end-to-end (YAML, hardware interface, f32 shared memory). Sensors (e.g. pressure) are included when the selected firmware template emits them. Set `boards.*.firmware_target` to the Cargo package to build (for example `rp2040`).
2. **ros2_control**: `inmoov_ros2_control.xacro`, without a hardware plugin: the xacro needs `hardware_plugin:=<package>/<class>`. The files a robot runs on come from its backend (see [Backends](#backends)). It has one `<ros2_control>` block per board in **`boards:`** document order. `hardware_name` / `node_name` / `publisher_topic` are derived and validated from each board id and YAML fields (see `schema.py`). Shoulder Y joints stay on whichever board the YAML assigns them to (typically `rp2040_torso_head`). Each actuated joint also gets `<command_interface name="torque_enable"/>` and `<command_interface name="position"><param name="min/max"/></command_interface>` from the URDF `<limit lower upper>` (radians); `LucySystemHardware` clamps position to those bounds in `write()` and `EmulatorSystem` reports the clamped command and copies `torque_enable` into shared memory. Calibration params on each joint are `offset` / `limit_min` / `limit_max` / `default` in **radians**.
3. **Controllers**: `controllers.yaml` with `joint_state_broadcaster`, one trajectory controller per board, and a `forward_command_controller/ForwardCommandController` bound to `interface_name: torque_enable` (same joints). **`extra_joints`** are URDF joints that are not any YAML actuator (passive / unmapped only; all actuator rows are trajectory-controlled regardless of `enabled`). Gazebo does not export `torque_enable`; its spawners skip those controllers.

The package is pure Python: it imports no ROS package (`test/test_core_is_ros_free.py` enforces it), so it runs without a ROS install apart from the xacro expansion. It reads the truth dir (or `robot_definition.yaml`) and writes only the cache.

Schema validation lives in `lucy_config_generator/schema.py` for reuse by **`lucy_config_pipeline`**.

## Backends

This package names no backend. Each backend is a Python package with its own ros2_control template, its own cache folder (`data_dir.backend_dir_for`) and one command, the one its `urdf@` unit runs:

```bash
python -m lucy_<backend>.stack <robot folder> <run folder> [--config <hardware yaml>]
```

It writes `robot.urdf`, `controllers.yaml`, `rsp.yaml` and `source.yaml` (the configuration they come from) into the run folder. Without `--config` it renders the active configuration, with it exactly that file. On an error it prints one message on stderr, exits 1 and leaves the previous files in place.

| Module | Role |
|--------|------|
| `stack_command.py` | `run_stack_command()`: arguments, configuration to render, errors |
| `control_files.py` | `ensure_control_files()`: ros2_control xacro and `controllers.yaml` of a backend, cached |
| `run_folder.py` | `staged_run_folder()` and `write_control_stack()`: replace the files of the run folder once all are written |
| `publish.py`, `stamp.py` | The cache: rendered again only when the configuration, the robot package or a template changes |

## Generated filenames (`generated_files`)

The ros2_control xacro and `controllers.yaml` basenames that `generate_config` writes are set in the hardware YAML. The section is **optional**; omitting it (or any key) falls back to `schema.GENERATED_FILES_DEFAULTS`.

```yaml
generated_files:
  ros2_control_xacro: inmoov_ros2_control.xacro   # written by `generate_config`
  controllers_yaml: controllers.yaml              # same
```

Values are **bare filenames** (no path separators). Resolve them in code with `schema.resolve_generated_files(data)`. What a robot runs on has the fixed names of its backend instead (`<backend>.xacro`, `controllers.yaml`).

The backends read the truth dir (`~/.local/share/lucy/robots/<pkg>/hardware`) and only write the cache (`~/.cache/lucy`). They generate from `active.yaml` while it matches the current `robot_definition.yaml` (or when there is no definition), and from the definition itself otherwise (`definition.generation_source`); they never create or edit a file in the truth dir. Seeding and reseeding the truth dir belong to `lucy_config_store`.

## xacro lookup

URDF expansion picks the first of: `xacro` on `PATH`; `python -m xacro` when the `xacro` module is importable; `ros2 run xacro xacro` when `ros2` is on `PATH`. If none is available it raises a `RuntimeError` listing the three options.

## CLI

```bash
# from the repo root, in pixi run shell
generate_config \
  --input ~/.local/share/lucy/robots/inmoov_urdf/hardware/active.yaml \
  --urdf modules/robots/inmoov_urdf/description/urdf/inmoov.urdf.xacro \
  --base-path modules/robots/inmoov_urdf/description \
  --output-dir /tmp/gen_out \
  --targets all
```

Options:

| Flag | Meaning |
|------|---------|
| `--targets` | `all` (default), `firmware`, `ros2_control`, or `controllers` |
| `--boards` | Optional comma-separated board ids (e.g. `rp2040_left_arm,rp2040_torso_head`) |

`--urdf`, `--base-path`, and `--controller-config` are passed to **`xacro`** the same way as robot-package tests so joint discovery matches the deployed robot.

## Actuator calibration fields

Required per actuator in the hardware YAML (radians):

| Field | Role |
|-------|------|
| `offset` | Servo-frame zero shift used by the hardware interface mapping |
| `limit_min` / `limit_max` | Servo-frame travel bounds |
| `default` | Servo-frame default pose (must lie in `[limit_min, limit_max]`) |

Also required: `direction` (`-1` or `1`) and `scale` (non-zero). Other angle field names are rejected by schema validation.

## Templates

Jinja2 sources live under `lucy_config_generator/lucy_config_generator/templates/`:

| Template | Output |
|----------|--------|
| `config_internal_only_board.c.j2` | Firmware config for `internal_servo_only` boards (radians) |
| `config_internal_i2c_board.c.j2` | Firmware config for `internal_servo_i2c_pwm` boards (radians) |
| `config_bus_servo_board.rs.j2` | Rust register layout for `bus_servo_only` boards |
| `ros2_control.xacro.j2` | One `<ros2_control>` block per board; emits `offset` / `limit_min` / `limit_max` / `default`. The plugin is the `hardware_plugin` xacro argument. The emulator and hardware templates extend it and fill its `plugin` block |
| `ros2_control_joint.xacro.j2` | Macro rendering one joint, shared by the ros2_control templates |
| `controllers.yaml.j2` | `controller_manager` + per-board trajectory and `torque_enable` forward controllers + `extra_joints` |

### Board class and firmware target

| `board_class` | Firmware template family |
|---------------|--------------------------|
| `internal_servo_only` | `config_internal_only_board.c.j2` |
| `internal_servo_i2c_pwm` | `config_internal_i2c_board.c.j2` |
| `bus_servo_only` | `config_bus_servo_board.rs.j2` |

The Cargo package to build and flash is `boards.*.firmware_target` in the hardware YAML (for example `rp2040` under `modules/backends/hardware/firmwares/`).

**Disabled actuators** (`enabled: false`): omitted from firmware device tables only (no device row on the MCU for that joint). They remain in **ros2_control** and in the per-board trajectory controller joint list so the stack stays uniform; firmware ignores commands at indices it does not own. **`extra_joints`** lists only URDF joints that are not any actuator row (typically passive links).

## Tests

```bash
colcon test --packages-select lucy_config_generator --event-handlers console_direct+
```

Golden files live in `test/fixtures/` alongside `test_mapping.yaml`. `test/test_position_limits_unified.py` checks that URDF position limits land on every actuator's `command_interface`.
