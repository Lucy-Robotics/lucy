# Lucy

[![CI: dev](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml?query=branch%3Adev)
[![CI: master](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml?query=branch%3Amaster)
[![E2E](https://github.com/Lucy-Robotics/lucy/actions/workflows/e2e.yml/badge.svg?branch=dev)](https://github.com/Lucy-Robotics/lucy/actions/workflows/e2e.yml?query=branch%3Adev)
[![Security](https://github.com/Lucy-Robotics/lucy/actions/workflows/security.yml/badge.svg?branch=dev)](https://github.com/Lucy-Robotics/lucy/actions/workflows/security.yml?query=branch%3Adev)
[![codecov](https://codecov.io/gh/Lucy-Robotics/lucy/branch/master/graph/badge.svg)](https://codecov.io/gh/Lucy-Robotics/lucy)
[![release](https://img.shields.io/github/v/release/Lucy-Robotics/lucy)](https://github.com/Lucy-Robotics/lucy/releases)
[![license](https://img.shields.io/github/license/Lucy-Robotics/lucy)](LICENSE)
[![Discord](https://img.shields.io/discord/1272611839775084564?label=Discord&logo=discord&logoColor=white&color=5865F2)](https://discord.com/invite/g4KNZ3eeBd)



Robot control for the InMoov humanoid and the SO-ARM101 arm, on ROS 2 Jazzy. ROS 2, Gazebo, RViz and the web control panel run **natively** on Linux, macOS and Windows through [Pixi](https://pixi.prefix.dev/) and [RoboStack](https://robostack.github.io/).

## Quickstart

### Requirements

- [Git](https://git-scm.com/downloads)
- [Python 3](https://www.python.org/downloads/)
- [Pixi](https://pixi.prefix.dev/latest/installation/) **≥ 0.85**

### Install

#### Linux and macOS

```bash
git clone https://github.com/Lucy-Robotics/lucy
cd lucy
python3 install.py

lucy
```

<details>
<summary>NixOS</summary>

You need to enable [nix-ld](https://github.com/nix-community/nix-ld) so the Pixi binaries can load the host dynamic linker (`programs.nix-ld.enable = true;`). For Gazebo and RViz, see the [platform notes](docs/developer_lucy_packages.md#platform-setup).
</details>

#### Windows

Download `Lucy.exe` from the [releases](https://github.com/Lucy-Robotics/lucy/releases) and run it.

The `lucy` command works in a new terminal after the install.

See [apps/windows](apps/windows/README.md).


#### Android

Experimental: see [Lucy on an Android phone](docs/INSTALL_ANDROID.md).

### Usage

#### TUI

Run `lucy` and pick **Launch** to open the TUI, where you choose what to start:

| Section | Choices |
|---------|---------|
| **Backend** | Emulator, Gazebo (optional **Headless**) or Hardware, one at a time |
| **Robot** | SO-ARM101 (default), InMoov or InMoov i2 |
| **Control Interfaces** | Control Panel (web UI), Lucy CLI |
| **Tools** | RViz, console, rqt |
| **Options** | ROS domain |

| Key | Action |
|-----|--------|
| **Up/Down** | Navigate |
| **Left/Right** | Fold or open a section, change the ROS domain |
| **Space** | Toggle an entry |
| **Enter** | Apply: start, stop or restart what changed |
| **Q**, **X** or **Esc** | Stop everything and exit |

Start with **Emulator + Control Panel**: the 3D view in the panel is enough for most work. The TUI runs in tmux: **`Ctrl+B` then `W`** lists its windows.

On Windows, `Lucy.exe` has the same choices.

#### CLI

| Command | What it does |
|---------|--------------|
| `lucy` | Opens the Lucy TUI |
| `lucy list` | Lists the modules |
| `lucy add <module>` | Adds a module |
| `lucy remove <module>` | Removes a module |
| `lucy install` | Installs and builds your modules again, which also repairs them |
| `lucy update` | Pulls the latest code, then runs `lucy install` |
| `lucy doctor` | Checks ROS 2 and the workspace |

## Supported Robots

| Robot | Package | Docs |
|-------|---------|------|
| SO-ARM101 | `so_arm101_urdf` | [Hardware setup](modules/robots/so_arm101_urdf/docs/HARDWARE_SETUP.md) |
| InMoov | `inmoov_urdf` | [modules/robots/inmoov_urdf](modules/robots/inmoov_urdf/README.md) |
| InMoov i2 | `inmoov_i2_urdf` | [modules/robots/inmoov_i2_urdf](modules/robots/inmoov_i2_urdf/README.md) |

Your robot is not in the list? [Add it](docs/adding_robot_packages.md). Lucy has drivers for Feetech bus servos and PWM servos; other motors need a driver.

## Run your robot

You can pick the backend in the **Backend** section of the Lucy TUI (`lucy`). Here is what each one offers, and where it runs:

| Backend | Linux | macOS | Windows | Android (experimental) |
|---------|-------|-------|---------|---------|
| **Emulator**: no physics, no hardware needed | ✓ | ✓ | ✓ | ✓ |
| **Hardware**: the real robot | ✓ | ✓ | ✓ | ✓ SO-101 |
| **Gazebo**: physics simulation | ✓ | ✓ | ✗ | not yet |

## Documentation

- [Developer guide](docs/developer_lucy_packages.md): developer install, platform notes, launch arguments, Pixi tasks.
- [Architecture](docs/architecture/README.md): system overview and diagrams.
- [Core packages](docs/core/DEVELOPER.md) and [ros2_control](docs/core/ROS2_CONTROL.md).

## Contributing

Contributions are welcome: bug reports, feature ideas, documentation and code. Read [CONTRIBUTING.md](.github/CONTRIBUTING.md) and the [Code of Conduct](.github/CODE_OF_CONDUCT.md).

## License

GNU General Public License v3.0, see [LICENSE](LICENSE). Robot meshes keep their own licenses, in each robot's `LICENSE-ASSETS.md`.
