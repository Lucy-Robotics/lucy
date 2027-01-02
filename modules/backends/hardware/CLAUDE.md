# backends/hardware

Rust code for the hardware backend: Feetech servo drivers on Linux, an RP2040 and an Arduino Mega board firmware, and the bridge between the host and those boards.

## Commands

There is no Cargo workspace: every crate and firmware is its own package. CI runs from `modules/backends/hardware`:

```sh
cargo fmt --manifest-path <pkg>/Cargo.toml -- --check
cargo clippy --manifest-path <pkg>/Cargo.toml --all-targets -- -D warnings
cargo clippy --manifest-path firmwares/rp2040/Cargo.toml --release -- -D warnings
cargo test --manifest-path <pkg>/Cargo.toml
cargo build --release
pixi run -e full firmware-test
```

`<pkg>` loops over `FIRMWARE_HOST_PACKAGES` in `.github/workflows/ci.yml`. `cargo build --release` runs in `firmwares/rp2040`, and in `firmwares/arduino_mega` with `LUCY_MEGA_BOARD_CONFIG=ci/config_ci.rs`. Run `pixi run firmware-setup` first for the toolchain.

## Layout

- `ros2_control_hardware` (`lucy_ros2_control_hardware`): C++ `LucySystemHardware` plugin on shared memory
- `ros` (`lucy_hardware`): Python side of the `hardware.urdf@` and `hardware.calibrated@` units: ros2_control template, cache, limits check
- `common/core`, `communication`, `host`, `security`, `telemetry`, `builder`: shared crates (`builder` does not compile yet and CI skips it)
- `drivers/feetech`, `pwm`, `pwm-servo`, `serial`: servo and bus drivers
- `firmwares/host`: Feetech bus over a USB serial adapter (package `lucy_host`)
- `firmwares/mcu_bridge`: relays shared memory to an RP2040 or Mega board (package `lucy_mcu_bridge`)
- `firmwares/rp2040`, `firmwares/arduino_mega`: board binaries
- `cmake`, `firmwares/*/package.xml`: colcon packaging
- `docs/architecture`: design notes

## Always

- Never move, torque-enable or take control of a real robot. Never flash a board, open a serial port or run a firmware binary. `cargo run` in `firmwares/rp2040` runs `elf2uf2-rs -d`, which writes to a connected board.
- Do not run `modules/backends/hardware/scripts/firmware_flash.py` or `firmware_flash_mega.py`. Only `firmware_cargo_each.py test|clean` is safe.
- The shared memory layout (`common/host`, `common/core`) matches `ros2_control_hardware`. Change both together.
- A frame change in `common/communication` needs the bridge and both boards rebuilt together.
- The Mega tables (`LUCY_MEGA_BOARD_CONFIG`) come from `modules/core/config_generator`. `firmwares/arduino_mega/ci/config_ci.rs` follows their shape.
- Package names, binary names and the `/tmp/.lucy_mcu_flashing_<serial_id>` lock are used by `modules/core/supervisor`, `modules/core/config_pipeline` and `launcher`. Search them before a change.
