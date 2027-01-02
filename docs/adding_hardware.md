# Add a motor or a board

Lucy drives motors in Rust, in [modules/backends/hardware](../modules/backends/hardware/README.md). A **driver** speaks to one motor family. A **firmware** runs the drivers, either on the computer or on a microcontroller board.

| You have | You write |
|----------|-----------|
| A motor plugged into the computer over USB serial | A driver, and its wiring in `firmwares/host` |
| A motor on a board Lucy already supports | A driver, and its wiring in that board's firmware |
| A new microcontroller board | A firmware, with the existing drivers |

Want help before you start? [Open an issue](https://github.com/Lucy-Robotics/lucy/issues) with the motor or board and its datasheet.

## Add a motor

1. Copy the closest driver in `modules/backends/hardware/drivers/`: `feetech` for motors on a serial bus, `pwm-servo` for PWM.
2. Implement `ActuatorGroup` ([actuator.rs](../modules/backends/hardware/common/core/src/actuator.rs)). At each tick, `update` sends the `Command` of each joint to the motors and fills its `State`. Positions are in radians: convert to motor units inside the driver.
3. Reach the motor through `SerialChannel` or `PwmChannel`, never through a port directly, so the same driver runs on the computer and on a board.
4. Describe the motors it drives in an `actuators.yaml` of `modules/drivers/control_chain/`, like [feetech](../modules/drivers/control_chain/feetech/actuators.yaml), and register it with the same `CMakeLists.txt` and `package.xml`. Robots then pick one with `model: <type>/<variant>`.
5. List the channel your driver needs in its `module.toml`, for example `requires = ["serial"]`.
6. Call the driver from `robot_tick` in the firmware's `src/config.rs`, and add it to that firmware's `Cargo.toml` and `module.toml`.
7. Test it without a motor, against a fake bus, like [feetech/tests](../modules/backends/hardware/drivers/feetech/tests). Run `pixi run firmware-test`.

## Add a board

1. Copy the closest firmware in `modules/backends/hardware/firmwares/`. `arduino_mega` is the shortest complete one.
2. Answer the host bridge, `mcu_bridge`: decode its command frames and reply with the joint states, using the `communication` crate.
3. Declare the board in the robot's hardware YAML (`boards:`). A new kind of board also needs a `board_class` in [lucy_config_generator](../modules/core/config_generator/README.md#board-class-and-firmware-target).
4. Build it in the `Firmware` job of [ci.yml](../.github/workflows/ci.yml).

## Before you power a motor

- Torque off means no motion.
- Every command goes through `PositionLimitGuard`.
- A board cuts torque when commands stop: the Arduino Mega does it after 200 ms.
- First tests: motor alone, nothing attached, power switch within reach.

Then use the hardware in a robot: [adding_robot_packages.md](adding_robot_packages.md).
