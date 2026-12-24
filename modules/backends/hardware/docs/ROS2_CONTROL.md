# ros2_control on Lucy (core packages + robot URDF)

ROS 2 **Jazzy**. Hardware plugin, f32 SHM contract, YAML, and launch. URDF / xacro blocks live in the active robot package (`inmoov_urdf` / `inmoov_i2_urdf` / `so_arm101_urdf` under `modules/robots/`); plugin binary in **`lucy_ros2_control_hardware`**.

**Related:**
- Pipeline / SHM: [`docs/core/architecture/pipeline_shm.md`](../../../../docs/core/architecture/pipeline_shm.md)
- Firmware paths: [`modules/backends/hardware/docs/architecture/firmware.md`](architecture/firmware.md)
- Control panel: [`control_panel/docs/architecture/overview.md`](../../../../control_panel/docs/architecture/overview.md)
- System overview: [`docs/architecture/overview.md`](../../../../docs/architecture/overview.md)
- [`DEVELOPER.md`](../../../../docs/core/DEVELOPER.md)

---

## 1. What is ros2_control ?

Layer between high-level motion and hardware (or sim): controller manager, controllers, broadcasters, and a hardware interface plugin (`read()` / `write()`).

Clients talk to **controllers**, not microcontrollers. On Lucy, the plugin writes **`f32` radians** into POSIX SHM (`ActuatorSharedState` / `JointTable`). Host consumers (`firmwares/host` for USB Feetech, or a host↔MCU bridge into Servo2040) read that SHM. The MCU does **not** mmap host SHM.

---

## 2. Lucy: components and packages

| Asset | Package | Notes |
|--------|---------|--------|
| **`LucySystemHardware`** | `lucy_ros2_control_hardware` | SHM writer for real hardware (`f32` rad + seq). |
| **`SharedMemoryChannel` / `ActuatorSharedState`** | `lucy_ros2_control_hardware` | HI ↔ host consumers layout. |
| **`firmwares/host`** | `modules/backends/hardware` | Host USB Feetech consumer of f32 SHM (SO-ARM101). |
| **`firmwares/rp2040`** | `modules/backends/hardware` | InMoov + SO-ARM101 UART Feetech / PWM / I2C via host↔MCU bridge. |
| Controllers YAML / xacro | robot package | From `lucy_config_generator` / pipeline. |

---

## 3. Data flow

No micro-ROS; no `/actuators/*` command topics for actuation. Detail in [`architecture/pipeline_shm.md`](../../../../docs/core/architecture/pipeline_shm.md).

`joint_state_broadcaster` is a **controller** under `controller_manager` (not a child of the HI). It publishes `/joint_states` from HI **state interfaces**.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"darkMode": true, "background": "#0d1117", "mainBkg": "#21262d", "primaryColor": "#21262d", "primaryTextColor": "#f0f6fc", "primaryBorderColor": "#00FF41", "secondaryColor": "#161b22", "secondaryTextColor": "#f0f6fc", "secondaryBorderColor": "#00FF41", "tertiaryColor": "#161b22", "tertiaryTextColor": "#f0f6fc", "tertiaryBorderColor": "#00FF41", "lineColor": "#00FF41", "textColor": "#f0f6fc", "nodeTextColor": "#f0f6fc", "edgeLabelBackground": "#161b22", "clusterBkg": "#0d1117", "clusterBorder": "#00FF41", "titleColor": "#f0f6fc"}}}%%
flowchart TB
  Clients["Clients"]
  CM["controller_manager"]
  HI["LucySystemHardware"]
  SHM["POSIX_SHM_f32"]
  LinuxFW["firmwares_linux"]
  Bridge["host_to_MCU_bridge"]
  FW["rp2040_servo2040"]
  JS["joint_state_broadcaster"]

  Clients -->|"trajectory"| CM
  CM <-->|"cmd / state ifaces"| HI
  CM --> JS
  JS -->|"/joint_states"| Topic["/joint_states"]
  HI <-->|"f32 rad + seq"| SHM
  SHM <-->|"SO101 USB Feetech"| LinuxFW
  SHM <-->|"not_on_MCU"| Bridge
  Bridge <-->|"CDC_or_serial"| FW
  linkStyle default stroke:#00FF41,stroke-width:2px
```

- **`/joint_states`**: from **`joint_state_broadcaster`** (reads HI state interfaces via CM).
- **SHM:** `/{node_name}` segment; `hw_commands[]` / `hw_positions[]` as **radians**; `command_seq` / `state_seq` / `heartbeat`.
- **YAML:** angles in **radians** (degrees only at LCP UI).

---

## 4. Hardware plugin behavior (`LucySystemHardware`)

| `use_gazebo_sim` | `use_mock_hardware` | Plugin |
|------------------|---------------------|--------|
| `false` | `false` | `lucy_ros2_control_hardware/LucySystemHardware` |
| `false` | `true`  | `lucy_emulator_control/EmulatorSystem` (emulator backend) |
| `true`  | *any*   | `gz_ros2_control/GazeboSimSystem` |

- `node_name` must match the SHM segment consumers use.
- `write()`: URDF clamp → joint→servo mapping as needed → write `hw_commands[]` radians.
- `command_seq`: `write()` bumps it by 2 every cycle (`SharedMemoryChannel::Access` takes the seqlock, odd while held). `read()` leaves it alone: `firmwares/host` waits for it to start its tick, so a bump means a new command.
- **Firmware link**: `read()` watches `link_state` and `heartbeat` (frozen after 250 ms). A lost link logs a warning and `read()` still returns `OK`, because `return_type::ERROR` would release the SHM and prevent reconnection. Positions stay frozen during the outage.
- **Torque after an outage:** `write()` sends torque off while the link is down. A torque request seen during that time stays refused after reconnection, until `torque_enable` goes to 0 on a healthy link (Control Robot OFF, then ON). Otherwise the controllers' last command would be reapplied at once, at maximum speed with `velocity = 0`. This also applies to a request made before the firmware's first connection.
- **Bridge side** (`firmwares/host`, `mcu_bridge`, through `common/host/src/bridge_link.rs`):
  - A bridge is silent (no `heartbeat`, no `state_seq`, no state) until `command_seq` changes after it attaches, and again once `command_seq` stays frozen for 1 s. Going silent drops torque and stores `link_state = Disconnected`, so a controller that stalled sees a lost link on its next `read()`. A restarted or recovering `hardware.control@` (restart after 2 s) then finds a still segment and recreates it.
  - The bridge leaves a segment that was unlinked or replaced and attaches to the new one. On Windows it also closes a silent segment, since a named mapping lives as long as one handle stays open. `mcu_bridge` also lets go of the segment before each wait that cannot step the link (board search, reflash, Mega bootloader), then attaches again with torque off until rearmed.
  - After attach, silence or detach, the bridge sends every command with torque off until one command has torque off on every joint. Only then is a torque request honored. A bump without a new payload makes the bridge pick up the one written before the outage again, so this is what keeps a stale torque-on command from coming back. Until then the bridge reports `link_state = Disconnected`, so `write()` sends torque off and the plugin requires its own rearm (`link_lost`) if torque was requested, even after a stall that ended with `write()`.
  - So the controller must run `write()` more than once a second: `update_rate` above 1 Hz. Below that the bridge counts it as gone.

> **Gazebo caveat.** Upstream `gz_ros2_control` (jazzy) may not apply `<command_interface>` min/max inside `write()`.

---

## 5. Launch entry points

| Launch | Notes |
|--------|-------|
| `ros2 launch lucy_bringup lucy.launch.py` | Web API + control; real hardware attaches SHM consumers |
| `ros2 launch <robot_package> control.launch.py` | Minimal control stack |
| Gazebo launches | Sim plugins |
| `lucy.launch.py backend:=mujoco` | `LucySystemHardware`, with `lucy_mujoco` as the SHM consumer |

---

## 6. Web control panel

Needs active controllers, `ros2_control_node` with `LucySystemHardware` (or Gazebo), and the selected SHM consumer (`firmwares/host` and/or host↔MCU bridge).

---

## 7. Operational pitfalls

1. Controllers inactive: `ros2 control list_controllers`.
2. Sim URDF on hardware: `use_gazebo_sim:=false`.
3. SHM `node_name` mismatch between HI and consumers.
4. **Encoding:** radians in YAML, HI (`double`, imposed by ros2_control), and SHM (`f32`, narrowed by the plugin). Driver edges map to Feetech ticks / PWM pulse.
5. Run GENERATE so URDF min/max land in xacro.
6. SO-ARM101: host `firmwares/host` vs Servo2040 UART: pick the matching board profile.
7. Agree `MAX_ACTUATORS` / `JointTable<N>` between HI and firmware consumers.

---

## 8. File index

| Path | Purpose |
|------|---------|
| `modules/backends/hardware/ros2_control_hardware/src/lucy_system.cpp` | HI plugin |
| `modules/backends/hardware/ros2_control_hardware/src/include/shared_memory_channel.hpp` | f32 SHM layout |
| Generator templates | xacro / board YAML / controllers |
| `modules/backends/hardware/` | RP2040 Servo2040 + host Feetech |

---

## 9. Config pipeline

VALIDATE → GENERATE (always) → optional BUILD/FLASH → RELOAD. See [`architecture/pipeline_shm.md`](../../../../docs/core/architecture/pipeline_shm.md).
