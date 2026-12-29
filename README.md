<p align="center">
  <img src="docs/assets/lucy_banner.svg" width="98%" alt="Lucy: one platform, any robot">
</p>

<div align="center">

Lucy is open-source software to control any robot. It works the same on real hardware and in simulation, and runs natively on Linux, macOS and Windows.

</div>

<div align="center">

[![CI: dev](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml?query=branch%3Adev)
[![CI: master](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Lucy-Robotics/lucy/actions/workflows/ci.yml?query=branch%3Amaster)
[![E2E](https://github.com/Lucy-Robotics/lucy/actions/workflows/e2e.yml/badge.svg?branch=dev)](https://github.com/Lucy-Robotics/lucy/actions/workflows/e2e.yml?query=branch%3Adev)
[![Security](https://github.com/Lucy-Robotics/lucy/actions/workflows/security.yml/badge.svg?branch=dev)](https://github.com/Lucy-Robotics/lucy/actions/workflows/security.yml?query=branch%3Adev)
[![codecov](https://codecov.io/gh/Lucy-Robotics/lucy/branch/master/graph/badge.svg)](https://codecov.io/gh/Lucy-Robotics/lucy)
[![release](https://img.shields.io/github/v/release/Lucy-Robotics/lucy)](https://github.com/Lucy-Robotics/lucy/releases)
[![license](https://img.shields.io/github/license/Lucy-Robotics/lucy)](LICENSE)
[![Discord](https://img.shields.io/discord/1272611839775084564?label=Discord&logo=discord&logoColor=white&color=5865F2)](https://discord.com/invite/g4KNZ3eeBd)

</div>

<p align="center">
  <img src="docs/assets/demo.webp" width="98%" alt="The Lucy Control Panel and the real SO-ARM101 making the same moves and lifting a bottle">
</p>

Lucy is built on ROS 2 Jazzy, installed with [Pixi](https://pixi.prefix.dev/) and [RoboStack](https://robostack.github.io/).

## Quickstart

### Install

#### Linux and macOS

```bash
curl -fsSL https://lucy-robotics.com/install | sh
```

`lucy add robocar_urdf` adds another robot or addon, `lucy add gazebo` a simulator. The folder is a clone of Lucy: change a file, and the next `lucy` compiles what you changed.

<details>
<summary>NixOS</summary>

You need to enable [nix-ld](https://github.com/nix-community/nix-ld) so the Pixi binaries can load the host dynamic linker (`programs.nix-ld.enable = true;`). For Gazebo and RViz, see the [platform notes](docs/developer_lucy_packages.md#platform-setup).
</details>

#### Windows

Download `Lucy.exe` from the [releases](https://github.com/Lucy-Robotics/lucy/releases) and run it.

The `lucy` command works in a new terminal after the install.

See [apps/windows](apps/windows/README.md).

#### With an AI coding agent

Claude Code, Codex or another agent can install Lucy for you. Paste this:

```text
Install Lucy from https://github.com/Lucy-Robotics/lucy by following the Quickstart in its README. Ask me before installing missing tools. Check that Lucy starts, then tell me how to start it without a robot.
```

#### From source

To compile all of Lucy on Linux and macOS, with [Git](https://git-scm.com/downloads), [Python 3](https://www.python.org/downloads/), [Pixi](https://pixi.prefix.dev/latest/installation/) **≥ 0.85** and [tmux](https://github.com/tmux/tmux/wiki/Installing):

```bash
git clone https://github.com/Lucy-Robotics/lucy
cd lucy
python3 install.py

lucy
```

#### Android

Experimental: see [Lucy on an Android phone](docs/INSTALL_ANDROID.md).

### First move

No robot needed, Lucy starts on the emulator:

1. Run `lucy`.
2. Open http://localhost:4004 and skip the guide.
3. Click **Take control** and move a slider: the arm follows.

### Usage

The `lucy` command is the same however you installed Lucy.

#### TUI

| Key | Action |
|-----|--------|
| **Up/Down** | Navigate |
| **Left/Right** | Fold or open a section, change the ROS domain |
| **Space** or **Enter** | Select an entry: Lucy starts, stops or restarts it at once |
| **Ctrl+B** then **W** | List the tmux windows |
| **Q**, **X** or **Esc** | Stop everything and exit |

#### CLI

| Command | What it does |
|---------|--------------|
| `lucy` | Opens the Lucy TUI, and the control panel in the browser once it is ready |
| `lucy --no-open` | Opens the Lucy TUI without opening the browser (or `LUCY_NO_OPEN=1` in `.env`) |
| `lucy list` | Lists the modules |
| `lucy add <module>` | Adds a module: a name of `lucy list`, or the address of a Git repository |
| `lucy remove <module>` | Removes a module |
| `lucy new addon <name>` | Writes an addon of your own from an example (also `robot` or `program`) |
| `lucy dev` | Shows each change of your modules as soon as you save it |
| `lucy stop` | Stops Lucy and its robot |
| `lucy install` | From source: installs and builds your modules again, which also repairs them |
| `lucy update` | Updates the modules of other makers. From source: also pulls the latest Lucy and installs it |
| `lucy build` | Rebuilds what changed |
| `lucy doctor` | Checks ROS 2 |
| `lucy uninstall` | Linux and macOS: removes Lucy, and asks before it removes your robot configurations. On Windows, use the **Uninstall** button |
| `lucy help` | Lists the commands, `lucy help add` explains one |

From source, on Linux and macOS, Tab completes the commands and the module names in bash and zsh: `lucy add <Tab>` lists the modules not installed yet, `lucy remove <Tab>` the ones you picked. If zsh does not complete yet, `install.py` prints the line to add to `~/.zshrc`. Not on Windows.

`lucy install`, `update`, `build`, `add` and `remove` show a progress bar per step and the last four lines of output. The full output goes to `~/.cache/lucy/install.log`; at the end, every warning and error line is printed again in full, ready to copy. Add `--plain` (or set `LUCY_PLAIN=1`) to print every line instead; that is also what you get in CI and pipes. With the live display, the control panel (yarn) and the ROS build run side by side; set `LUCY_JOBS=1` to run the steps one after the other (default `2`; `--plain`, CI and pipes are always sequential).

## Addons

Add anything you want to Lucy: install an addon, like `lucy add teleop_leader`, or [write your own](docs/adding_addons.md) with `lucy new addon my_button`.

| Hand tracking | Leader arm |
|:---:|:---:|
| <img src="docs/assets/hand_tracking.webp" alt="The SO-ARM101 gripper opening and closing with a hand seen by the webcam"> | <img src="docs/assets/leader_arm.webp" alt="The SO-ARM101 in the 3D view copying the pose of a leader arm"> |
| `teleop_hand`: the robot follows your hand on camera | `teleop_leader`: the robot copies a SO-101 leader arm |

More addons, such as poses, sensors and video streaming, are in [modules/addons](modules/addons).

## Supported Hardware

### Robots

| Robot | Support |
|-------|---------|
| [SO-ARM101](modules/robots/so_arm101_urdf/docs/HARDWARE_SETUP.md) | Stable |
| [InMoov](modules/robots/inmoov_urdf/README.md) | Experimental |
| [InMoov i2](modules/robots/inmoov_i2_urdf/README.md) | Experimental |

Your robot is not in the list? [Add it](docs/adding_robot_packages.md): `lucy new robot my_arm` writes one that already works.

### Motors and boards

| Motor | Board | Support |
|-------|-------|---------|
| Feetech STS3215 | USB servo adapter | Stable |
| PWM servos | Servo 2040 | WIP |
| PWM servos | [Arduino Mega 2560](modules/backends/hardware/firmwares/arduino_mega/README.md) | Experimental |

Your motor or board is not in the list? [Add it](docs/adding_hardware.md).

## Run your robot

You can pick the backend in the **Backend** section of the Lucy TUI (`lucy`). Here is what each one offers, and where it runs:

| Backend | Linux | macOS | Windows | Android (experimental) |
|---------|-------|-------|---------|---------|
| **Emulator**: no physics, no hardware needed | ✓ | ✓ | ✓ | ✓ |
| **Hardware**: the real robot | ✓ | ✓ | ✓ | ✓ SO-101 |
| **Gazebo**: physics simulation | ✓ | ✓ | ✗ | ✗ |

## Glossary

| Term | Meaning |
|------|---------|
| **Joint** | One articulation of the robot. It is what you move in Lucy |
| **Backend** | What executes the joint commands: emulator, Gazebo or hardware |
| **Module** | Anything you add or remove with `lucy add` and `lucy remove`: a backend, a robot or an addon |
| **Addon** | A module that adds an optional feature, such as teleoperation, poses or cameras |
| **Robot package** | The module that describes one robot: its model, motors and sensors |
| **Control Panel** | The web interface to see, move and calibrate the robot |

## Documentation

- [Developer guide](docs/developer_lucy_packages.md): developer install, platform notes, launch arguments, Pixi tasks.
- [Architecture](docs/architecture/README.md): system overview and diagrams.
- [Core packages](docs/core/DEVELOPER.md), [ros2_control](modules/backends/hardware/docs/ROS2_CONTROL.md) and the [Universal API](docs/core/UNIVERSAL_API.md).

## Contributing

Contributions are welcome: bug reports, feature ideas, documentation and code. Read [CONTRIBUTING.md](.github/CONTRIBUTING.md) and the [Code of Conduct](.github/CODE_OF_CONDUCT.md).

## License

GNU General Public License v3.0, see [LICENSE](LICENSE). Robot meshes keep their own licenses, in each robot's `LICENSE-ASSETS.md`.
