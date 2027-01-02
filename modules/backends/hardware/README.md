# Hardware backend (firmware)

Rust firmware and host bridges for the hardware backend of Lucy (the `hardware.*@` lucyd units): the host bridges read the `f32` radian commands that `LucySystemHardware` writes to shared memory and drive the servos, directly over USB serial or through a microcontroller board. Architecture: [docs/architecture/firmware.md](docs/architecture/firmware.md).

## Quick start (Pixi)

`python3 install.py` runs `pixi run firmware-setup` and colcon builds the firmwares with the rest of the repo. From the repo root:

```bash
pixi run firmware-setup              # rustup, thumbv6m target, elf2uf2-rs, udev rules (Linux)
pixi run firmware-build-host        # host firmware for USB-serial servos (SO-ARM101)
pixi run firmware-build-mcu-bridge   # host bridge to microcontroller boards
pixi run firmware-build-rp2040       # RP2040 UF2 (also builds mcu_bridge)
pixi run firmware-flash              # build and flash the RP2040
pixi run firmware-flash-mega <board> # Arduino Mega boards
pixi run firmware-test               # cargo test per crate
```

In the Control Panel, **Configuration → ACTIVATE** runs the same build and flash through `lucy_config_pipeline`.

## Layout

| Path | Role |
|------|------|
| `common/` | Shared Rust crates: `core`, `communication`, `security`, `telemetry`, `host`, `builder` (YAML to `config.rs` codegen) |
| `drivers/` | Motor drivers `feetech` and `pwm-servo`, channel traits `pwm` and `serial` |
| `firmwares/host` | Host firmware: USB-serial Feetech servos (colcon package `lucy_host`) |
| `firmwares/mcu_bridge` | Host bridge to microcontroller boards (`lucy_mcu_bridge`) |
| `firmwares/rp2040` | Bare-metal RP2040 binary (`lucy_rp2040`) |
| `firmwares/arduino_mega` | Arduino Mega firmware, see its [README](firmwares/arduino_mega/README.md) |
| `cmake/` | CMake glue that lets colcon build the Cargo packages |

There is no Cargo workspace: each crate and firmware builds on its own. `lucy_control_supervisor` starts the bridge that the robot package names in `config/control.launch.yaml` (`bridge: host` or `bridge: mcu_bridge`).

## Config

`lucy_config_generator` writes the per-board config from the robot's hardware YAML. For a manual RP2040 build, place `firmwares/rp2040/config.yaml`; `build.rs` calls `builder::build_config`.

## Measured figures of the STS3215

`../../drivers/control_chain/feetech/actuators.yaml` cites the files its `dynamics` come from, for the 12 V servo and for the 7.4 V one. In the names of those files:

- `load_per_rad`: 0.166 * error_gain_ratio * P, with P the 16 of `PositionGains::SO101` in `gains.rs`
- `stiffness`: load_per_rad * volts * kt / R
- `velocity_gain`: kt^2 / R
- `damping`: friction_viscous
- `goal_speed`: max_velocity
- `goal_acceleration`: `MAXIMUM_ACCELERATION` in `gains.rs` * 100 steps/s^2, 4096 steps per turn

## Troubleshooting

- `cargo not found`: run `pixi run firmware-setup`.
- Linux serial permission: `sudo usermod -aG dialout $USER`, then log in again (`firmware-setup` also installs the udev rules).
- Flash verify fails: check the USB cable, BOOTSEL and the Modbus slave address.
