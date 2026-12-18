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

## Requirements

| Requirement | Linux | macOS | Windows |
|-------------|-------|-------|---------|
| [Git](https://git-scm.com/downloads) | ✓ | ✓ | ✓ (installed by Lucy.exe) |
| [Python 3](https://www.python.org/downloads/) | ✓ | ✓ | ✓ (installed by Lucy.exe) |
| [Pixi](https://pixi.prefix.dev/latest/installation/) **≥ 0.85** (installed by `install.py` if missing) | ✓ | ✓ | ✓ |
| **tmux** (installed by `install.py` with `pixi global install tmux` if missing) | ✓ | ✓ | not used |

ROS packages are installed by Pixi into `.pixi/`. Do not use `rosdep` (see [docs/pixi_setup.md](docs/pixi_setup.md)).

## Install

### Linux and macOS

```bash
git clone https://github.com/Lucy-Robotics/lucy && cd lucy && python3 install.py --profile default
lucy
```

`--profile` picks what to install: `minimal` (the SO-101 on the emulator), `default` (adds the hardware backend and the usual addons), `default_inmoov` (an InMoov on the hardware backend) or `full` (every module). RViz and rqt come with `lucy add ros_gui`. `install.py` also puts the `lucy` command on your PATH. `lucy` starts Lucy: see [Start Lucy](#start-lucy).

To install only some modules, list them; Core is always included:

```bash
python3 install.py --modules so_arm101_urdf,teleop_hand
```

| Command | What it does |
|---------|--------------|
| `lucy` | Opens the Lucy Workspace Manager |
| `./lucy` | Same, from the repo root: runs this checkout, not the installed one |
| `lucy list` | Lists the modules: the ones you picked and the ones they need |
| `lucy add <module>` | Adds a module and builds what it needs |
| `lucy remove <module>` | Removes a module and what nothing else needs |
| `lucy install` | Installs and builds your modules again, which also repairs them |
| `lucy update` | Pulls the latest code, then runs `lucy install` |
| `lucy doctor` | Checks ROS 2 and the workspace |

**NixOS:** enable [nix-ld](https://github.com/nix-community/nix-ld) so the Pixi binaries can load the host dynamic linker (`programs.nix-ld.enable = true;`). For Gazebo and RViz, see the [platform notes](docs/developer_lucy_packages.md#platform-setup).

### Android

Experimental: see [Lucy on an Android phone](docs/INSTALL_ANDROID.md).

### Windows

Download `LucyRobotics.Lucy-stable-Setup.exe` from the [releases](https://github.com/Lucy-Robotics/lucy/releases) and run it. It installs Lucy.exe, which clones the repo, installs everything and then becomes the launcher. See [apps/windows](apps/windows/README.md). The `lucy` command works in a new terminal after the install.

Keep the clone in a path **without spaces**: Pixi console scripts (colcon, pytest, ROS 2 nodes) cannot start from one.

On Windows the hardware backend drives a USB SO-101; the Gazebo backend refuses to start there ([pal_statistics#27](https://github.com/pal-robotics/pal_statistics/issues/27)), and microcontroller firmwares are built and flashed from Linux or macOS. Without Lucy.exe, `python Lucy.py` installs and then lists the `pixi run` tasks to start in separate terminals.

## Start Lucy

1. Run `lucy`, or `python3 Lucy.py` from the clone. The **Lucy Workspace Manager** menu opens. On a first run it offers to install Lucy: press **Enter**.
2. Select **Launch** and press **Enter**. A tmux session opens on the **Lucy Launch Screen**.
3. Wait for **Core** and **Control Panel** to start by themselves: the first time with the SO-ARM101 on the Emulator, then with the robot and backend you last applied. In Developer Mode, only your last applied selection starts.
4. Open the Control Panel at [http://localhost:4004](http://localhost:4004). Its 3D view is enough for most work.
5. To change the robot, backend or tools, toggle entries with **Space**, then press **Enter** to apply.
6. To stop, press **Q**: it stops every process and closes the session.

On Windows, Lucy.exe shows the same Launch Screen in its own window and starts Core and the Control Panel the same way. Closing the window stops everything.

The other menu items: **Update** pulls the latest code and installs it again, **Rebuild** rebuilds the workspace, **Developer Mode** serves the panel from its dev server.

### The Launch Screen

| Key | Action |
|-----|--------|
| **Up/Down** | Navigate |
| **Space** | Toggle an entry |
| **Enter** | Apply changes / Start / Restart |
| **Q**, **X** or **Esc** | Stop all processes and exit |

Entries:

- **Core**: the robot stack (`lucy_bringup`).
- **Robot**: SO-ARM101 (default), InMoov or InMoov i2.
- **Backend**, one at a time: Emulator, Gazebo (optional **Headless**) or Hardware.
- **Control interfaces**: Control Panel (web UI), Lucy CLI.
- **Tools**: RViz, Console, rqt.

Core, the Control Panel and each tool run in their own tmux window: **`Ctrl+B` then `W`** lists them.

## Robots

| Robot | Package | Docs |
|-------|---------|------|
| SO-ARM101 | `so_arm101_urdf` | [Hardware setup](modules/robots/so_arm101_urdf/docs/HARDWARE_SETUP.md) |
| InMoov | `inmoov_urdf` | [modules/robots/inmoov_urdf](modules/robots/inmoov_urdf/README.md) |
| InMoov i2 | `inmoov_i2_urdf` | [modules/robots/inmoov_i2_urdf](modules/robots/inmoov_i2_urdf/README.md) |

Without the Launch Screen, pick the robot with `LUCY_ROBOT_PACKAGE`:

```bash
LUCY_ROBOT_PACKAGE=so_arm101_urdf pixi run hardware
```

To add a robot, see [docs/adding_robot_packages.md](docs/adding_robot_packages.md).

## Repository layout

| Folder | Contents |
|--------|----------|
| [modules/core/](modules/core/README.md) | Essential ROS 2 packages: bringup, config pipeline and generator, calibration, supervisor, ros2_control plugin, messages |
| [modules/backends/hardware/](modules/backends/hardware/README.md) | Embedded firmware for the hardware backend |
| [modules/addons/](modules/addons) | Addons: `video_stream` (camera_ros), `teleop_hand` (hand tracking), [`teleop_leader`](modules/addons/teleop_leader/ros/README.md) (SO-101 leader arm), `poses`, `sensors`, `random`, `cli` (lucy_cli) |
| [modules/robots/](modules/robots) | Robot description packages |
| [control_panel/](control_panel/README.md) | Web control panel |
| [apps/windows/](apps/windows/README.md) | Lucy.exe, the Windows installer and launcher |
| [tools/mesh_tools/](tools/mesh_tools/README.md) | Mesh to compressed GLB converter |
| [installer/](installer) | `install.py` helpers, module catalog, the `lucy` command |
| [launcher/](launcher) | Launch Screen, its config and launch scripts |
| [docs/](docs) | Developer docs |

## Documentation

- [Developer guide](docs/developer_lucy_packages.md): developer install, platform notes, launch arguments, Pixi tasks.
- [Architecture](docs/architecture/README.md): system overview and diagrams.
- [Core packages](docs/core/DEVELOPER.md) and [ros2_control](docs/core/ROS2_CONTROL.md).

## Contributing

Contributions are welcome: bug reports, feature ideas, documentation and code. Read [CONTRIBUTING.md](.github/CONTRIBUTING.md) and the [Code of Conduct](.github/CODE_OF_CONDUCT.md).

## License

GNU General Public License v3.0, see [LICENSE](LICENSE). Robot meshes keep their own licenses, in each robot's `LICENSE-ASSETS.md`.

[Lucy](https://lucy-robotics.com) builds on the [InMoov](https://inmoov.fr/) open-source humanoid project and the [SO101](https://huggingface.co/docs/lerobot/en/so101).
