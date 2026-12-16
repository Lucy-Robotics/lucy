# lucy_calibration

Owns the calibration rules (`lucy_calibration.rules`), the calibration session, the arm identity and gate, and `calibration_node`.

The truth config files under `~/.local/share/lucy`, the `ConfigStore` over them and the seeding from `robot_definition.yaml` live in [`lucy_config_store`](../config_store/), which this package depends on.

Depends on `lucy_config_store` and `lucy_config_generator`. `lucy_config_pipeline` does not depend on this package.

## Layout

| Path | Role |
|------|------|
| `rules/` | calibration rules |
| `session/` | calibration session |
| `gate.py`, `identity.py`, `control_lock.py` | gate, arm identity, control lock protocol |
| `firmware_client.py`, `sim_backend.py` | the firmware client, and the test double that stands in for it |
| `ros/` | `calibration_node` and its ROS helpers |

## calibration_node

Started by the hardware backend (`hardware.calibration@`), for robots whose package has a `config/hardware/calibration_profile.yaml`; the others just idle.

- `/lucy/calibration/command` (`lucy_msgs/srv/CalibrationCommand`), `/lucy/calibration/status` (latched JSON): the wizard's session.
- `/lucy/hardware_identity` (`lucy_msgs/srv/GetHardwareIdentity`): which arm is connected, and whether it may be driven.
- Calls `/lucy/control_lock` (`lucy_msgs/srv/ControlLock`, served by the client registry): held during a session, and while the arm isn't identified.

It reaches the servos only through the host firmware's maintenance socket. Every EEPROM change is journaled first to `hardware/.calibration_session.yaml`, so an interrupted session can be restored.

## Core and ros

Everything under `lucy_calibration/` except `ros/` is pure Python: rules, session, firmware client, identity, gate, `ControlLock` protocol. It imports no ROS package, `lucy_config_pipeline` or `src`, and `test/test_core_is_ros_free.py` enforces it.

`lucy_calibration/ros/` is the thin ROS layer: the node, the control lock service client, robot root inference and a future wait helper.

The tests run under `colcon test` and with `python3 -m pytest lucy_calibration/test` (the ROS ones skip without rclpy).
