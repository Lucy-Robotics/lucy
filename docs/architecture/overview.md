# Lucy system architecture

High-level view of the **Lucy repo folders** as black boxes, plus
**external actors** (control panel in the browser, MCU boards, actuators,
cameras, Gazebo). Internals are in [docs/core/architecture/](../core/architecture/README.md),
[modules/backends/hardware/docs/architecture/](../../modules/backends/hardware/docs/architecture/README.md)
and [control_panel/docs/architecture/](../../control_panel/docs/architecture/overview.md).
Index: [README.md](./README.md). Conventions for authors: [GUIDE.md](./GUIDE.md).

## System schematic

**UML Component (system context)**: Lucy repo boundary and external actors.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"darkMode": true, "background": "#0d1117", "mainBkg": "#21262d", "primaryColor": "#21262d", "primaryTextColor": "#f0f6fc", "primaryBorderColor": "#00FF41", "secondaryColor": "#161b22", "secondaryTextColor": "#f0f6fc", "secondaryBorderColor": "#00FF41", "tertiaryColor": "#161b22", "tertiaryTextColor": "#f0f6fc", "tertiaryBorderColor": "#00FF41", "lineColor": "#00FF41", "textColor": "#f0f6fc", "nodeTextColor": "#f0f6fc", "edgeLabelBackground": "#161b22", "clusterBkg": "#0d1117", "clusterBorder": "#00FF41", "titleColor": "#f0f6fc"}}}%%
flowchart TB
  subgraph externalUi ["External UI"]
    LCP["control_panel\nBrowser"]
  end

  subgraph lucyRepo ["lucy"]
    Pixi["workspace\nPixi_launcher"]
    ROS["core"]
    FW["modules/backends/hardware"]
    Robots["robots"]
  end

  subgraph externalHw ["External hardware"]
    MCU["MCU"]
    Actuators["Actuators"]
    Cams["Cameras"]
  end

  subgraph externalSim ["External simulation"]
    Gazebo["Gazebo_RViz"]
  end

  LCP -->|"WebSocket /api/ros\nROS topics actions"| ROS
  Pixi -.->|"serve / launch"| LCP
  Pixi --> ROS
  Pixi --> FW
  Pixi --> Robots
  Robots -->|"URDF robot_definition.yaml"| ROS
  ROS -.->|"generate build flash"| FW
  ROS -->|"USB CDC Modbus RTU"| MCU
  FW -.->|"UF2"| MCU
  MCU --> Actuators
  Cams -->|"image topics"| ROS
  ROS -->|"image topics"| LCP
  ROS -->|"joint_states TF"| Gazebo
  Gazebo -->|"gz_ros2_control"| Robots

  linkStyle default stroke:#00FF41,stroke-width:2px
```

| Node | Meaning |
|------|---------|
| `control_panel` | External UI: React app in the browser (lucy_api client) |
| `installer`, `launcher` | Pixi env, `install.py`, Control Center / launch |
| `core` | Bringup, config pipeline and generator, calibration, supervisor, msgs |
| `modules/backends/hardware` | Firmwares, host bridges and generated files of the hardware backend |
| `modules/drivers/control_chain` | ros2_control plugin, torque gate and servo figures of the hardware and MuJoCo backends |
| `modules/backends/emulator` | Emulator units, ros2_control plugin and generated files |
| `modules/backends/gazebo` | Gazebo units, worlds and plugins, shared by the robot packages |
| `robots` | `*_urdf` packages (`inmoov_urdf`, `inmoov_i2_urdf`, `so_arm101_urdf`, `unitree_g1_urdf`) |
| `MCU` | Microcontrollers |
| `Actuators` | PWM and/or UART bus motors (and related I2C/ADC devices when configured) |
| `Gazebo_RViz` | Gazebo backend and viewer; no Modbus |

## How the pieces connect (hardware backend)

| From | To | Path |
|------|-----|------|
| `control_panel` (browser) | `core` | lucy_api WebSocket: trajectories, config services/actions, camera subscribe |
| Robot packages (`modules/robots/*_urdf`) | `core` | URDF + `config/robot_definition.yaml`; calibrated limits in `~/.local/share/lucy/robots/<pkg>/hardware/active.yaml` (radians) |
| Config pipeline | `modules/backends/hardware` | Per-board YAML → Cargo build → UF2 flash |
| ros2_control | MCU or servos | `LucySystemHardware` → SHM → host bridge (`lucy_mcu_bridge` to the MCU over USB Modbus, or `lucy_host` to USB-serial servos) |
| MCU | Actuators | PWM and/or UART bus (plus I2C/ADC when configured) |
| Cameras | Control panel | ROS image topics through bringup → lucy_api |
| Gazebo | Robot | `gz_ros2_control`, **no** SHM/Modbus |

## Units (cross-cutting)

| Layer | Unit |
|-------|------|
| Robot hardware YAML | radians |
| Control panel editors | degrees (UI only) |
| SHM + Modbus registers | milliradians |

## Multi-robot

The launcher's `robot_package` selects which robot package's URDF and
hardware config the stack uses. `domain_id:=` keeps several robots apart on one network.

## Related

- [Architecture index](README.md)
- [Architecture guide](GUIDE.md)
- [ros2_control notes](../../modules/backends/hardware/docs/ROS2_CONTROL.md)
- [Pipeline / SHM](../core/architecture/pipeline_shm.md)
- [Firmware](../../modules/backends/hardware/docs/architecture/firmware.md)
