# Lucy Bringup Package

System launch files of Lucy (package `lucy_bringup`). The tmux helpers and the RealSense and audio notes target an NVIDIA Jetson AGX Orin.

## Overview

**`lucy.launch.py`** is the **single main entry**: it **always** includes **`web_ros_api.launch.py`** (**lucy_api** + **lucy_config_pipeline** for the control panel), then the robot package's ros2_control stack on the chosen backend (`backend:=`). Invalid combinations stop the launch with a **`RuntimeError`** that names the fix.

| Argument | Default | Meaning |
|----------|---------|---------|
| **`backend`** | `emulator` | **`emulator`**: ros2_control on mock hardware (no robot, no simulator). **`gazebo`**: the robot package's **`gazebo.launch.py`**. **`mujoco`**: physics behind the same hardware interface as the real robot (**`lucy_mujoco`**, `lucy add mujoco`). **`hardware`**: the physical robot. Refused: hardware is not a lucy_bringup backend. Calibration and the `require_calibrated` gate are lucyd units, so start the robot's unit: `pixi run lucyctl -- start <robot_package>.robot@<instance> --arg <robot_package>`. |
| *robot package* `bridge:` | *(none)* | Set in the robot package's **`config/control.launch.yaml`**. **`host`**: the host drives USB-serial servos (`lucy_host`, e.g. SO-ARM101). **`mcu_bridge`**: the host relays to the microcontroller boards of the active hardware YAML (`lucy_mcu_bridge`). Under lucyd the bridges are units of the robot module, not started by this launch. |
| **`rviz`** | `false` | RViz2 with the **`robot_package`** RViz config (sim time in **`backend:=gazebo`**). |
| **`headless`** | `false` | Simulators only, no window. Gazebo: server-only gz-sim with EGL rendering, cameras still work without an X server. |
| **`domain_id`** | `$ROS_DOMAIN_ID`, else `0` | **`ROS_DOMAIN_ID`** (0-101) for every process of the launch. One domain per robot on a shared network; tools run beside it (`ros2 topic`, rqt, lucy-cli) need the same `ROS_DOMAIN_ID`. |
| **`robot_package`** | sole installed robot package, else `inmoov_urdf` | **`control.launch.py`**, config paths, RViz config share |
| **`config_dir`** | *(empty)* | Override hardware YAML dir for **lucy_config_pipeline** |
| **`urdf_path`**, **`base_path`**, **`controllers_yaml`** | *(empty = robot package defaults)* | Overrides of the robot package's `config/control.launch.yaml` |

## Running

From the repo root, after `python3 install.py`. `python3 Lucy.py` starts this launch for you; to run it by hand:

```bash
pixi run shell     # ROS overlay of the repo

# Emulator backend (default)
ros2 launch lucy_bringup lucy.launch.py

# Emulator backend + RViz
ros2 launch lucy_bringup lucy.launch.py rviz:=true

# Gazebo backend, server only
ros2 launch lucy_bringup lucy.launch.py backend:=gazebo headless:=true

# Second robot on the same network
ros2 launch lucy_bringup lucy.launch.py backend:=gazebo domain_id:=3

# Hardware backend: not a lucy_bringup backend, start the robot's lucyd unit
pixi run lucyctl -- start so_arm101_urdf.robot@so1 --arg so_arm101_urdf
```

### Jetson tmux helpers (`system_scripts/`)

`launch_lucy.sh`, `check_lucy.sh` and `stop_lucy.sh` are older Jetson helpers, installed to `install/lib/lucy_bringup/`. They predate this repo layout: they look for the control panel under `src/lucy_control_panel` and fall back to `~/lucy_ws` when `LUCY_WS` is unset. The launcher (`Lucy.py`) does not use them. `launch_lucy.sh` runs `pixi run lucyd` in the top pane and starts `${LUCY_ROBOT_PACKAGE:-so_arm101_urdf}.robot@${LUCY_INSTANCE:-robot1} --arg <robot_package>` from the debug pane, from the repo root (`LUCY_WS`).

## Launch Arguments

**`lucy.launch.py`:** **`backend`**, **`rviz`**, **`headless`**, **`domain_id`**, `robot_package`, `config_dir`, `urdf_path`, `base_path`, `controllers_yaml` (see **Overview** table, or `ros2 launch lucy_bringup lucy.launch.py --show-args`).

## Jetson requirements

- Ubuntu 24.04 on NVIDIA Jetson AGX Orin
- tmux
- Two RP2040 controllers connected via USB
- Intel RealSense D435i camera (see [REALSENSE.md](../../addons/video_stream/ros/REALSENSE.md) for details)

## Troubleshooting

### ROS Nodes Not Communicating

```bash
# Check all nodes
ros2 node list

# Check topics
ros2 topic list

# Check audio topics
ros2 topic echo /audio
ros2 topic hz /audio
```

### Audio Underrun Warnings

**Note:** PortAudio underrun warnings are **normal and expected** when:
- No audio is being published to `/audio` topic
- Audio source stops temporarily
- System is idle

These are informational warnings, not errors. The system continues to function normally. You can safely ignore them. They will stop when audio data starts flowing again.

## Files

```
modules/core/bringup/          # package lucy_bringup
├── launch/
│   ├── lucy.launch.py                    # Main entry (backend, rviz, domain_id, …)
│   └── web_ros_api.launch.py             # lucy_api + lucy_config_pipeline only (backend:= required)
├── system_scripts/
│   ├── launch_lucy.sh          # Jetson tmux helper (old layout)
│   ├── stop_lucy.sh            # Graceful shutdown
│   ├── check_lucy.sh           # Health check
│   └── lucy_workspace.zsh.inc  # Shared workspace path resolution (sourced by scripts)
├── CMakeLists.txt
├── package.xml
└── README.md                    # This file
```

## Camera System

The Lucy robot uses an **Intel RealSense D435i** stereo depth camera for vision and depth sensing.

**Key Features:**
- Color stream: 1920x1080 @ 30fps
- Depth stream: 1280x720 @ 30fps
- Aligned depth-to-color images
- IMU data (accelerometer + gyroscope @ 400Hz)
- Spatial and temporal filters for depth quality

**Topics:** All camera topics are published under `/realsense/` namespace.

For complete documentation, installation instructions, troubleshooting, and usage examples, see **[REALSENSE.md](../../addons/video_stream/ros/REALSENSE.md)**.

## License

GPL-3.0, see the root [LICENSE](../../../LICENSE).

Copyright 2026 Lucy Robotics Team

Known gap: `lucy_control_supervisor`'s `control_supervisor.launch.py` and `<robot> control.launch.py use_mock_hardware:=false` are not guarded against hardware; the supervisor has its own uncalibrated gate.
