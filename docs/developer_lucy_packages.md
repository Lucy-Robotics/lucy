# Lucy developer guide

Developer install, platform notes and launch workflows. Install and the Control Center basics are in the top-level [README](../README.md).

## Repository layout

| Folder | Contents |
|--------|----------|
| [modules/core/](../modules/core/README.md) | Essential ROS 2 packages: bringup, config pipeline and generator, calibration, supervisor, messages |
| [modules/backends/hardware/](../modules/backends/hardware/README.md) | Embedded firmware for the hardware backend |
| [modules/drivers/control_chain/](../modules/drivers/control_chain) | What the hardware and MuJoCo backends share: ros2_control plugin, torque gate, servo figures |
| [modules/addons/](../modules/addons) | Addons: `video_stream` (camera_ros), `teleop_hand` (hand tracking), [`teleop_leader`](../modules/addons/teleop_leader/ros/README.md) (SO-101 leader arm), `poses`, `sensors`, `random`, `reset`, `cli` (lucy_cli) |
| [modules/robots/](../modules/robots) | Robot description packages |
| [control_panel/](../control_panel/README.md) | Web control panel |
| [apps/windows/](../apps/windows/README.md) | Lucy.exe, the Windows installer and launcher |
| [tools/mesh_tools/](../tools/mesh_tools/README.md) | Mesh to compressed GLB converter |
| [installer/](../installer) | `install.py` helpers, module catalog, the `lucy` command, the examples of `lucy new` |
| [launcher/](../launcher) | Control Center launcher, its config and launch scripts |
| [docs/](../docs) | Developer docs |

## Developer install

Set `DEV=true` in `.env` at the repo root (template: [.env.example](../.env.example)), or run `python3 install.py --developer`.

| Effect | |
|--------|--|
| Control panel | Vite dev server instead of a production build |
| Control Center | Core and Control Panel are not started on Launch; your saved selection is |

### Local overrides (gitignored)

| File | Purpose |
|------|---------|
| `launcher/config/launcher_config.json.local` | Replaces [launcher_config.json](../launcher/config/launcher_config.json), for example to add a robot while you work on it. Start from [launcher_config.json.local.example](../launcher/config/launcher_config.json.local.example). |
| `.env` (repo root) | Ports, GUI overrides, `DEV=` |

## Platform setup

### Linux

**Wayland:** RViz and Gazebo may need `xhost +local:` or an X11 session.

**Jetson (Orin, AGX, Nano, Thor):** Pixi ships conda Mesa/GLVND ahead of the Tegra driver, which breaks Gazebo ogre2. [launcher/scripts/nix_gl_env.sh](../launcher/scripts/nix_gl_env.sh) detects Jetson, prepends `/usr/lib/aarch64-linux-gnu/nvidia` and `tegra` and sets the NVIDIA EGL vendor. [launcher/scripts/gz_rendering_env.sh](../launcher/scripts/gz_rendering_env.sh) finds the ogre2 plugin paths. The Gazebo units need no display. Do not set `LUCY_NIX_GL=0` on Jetson. Override: `LUCY_GPU_MODE=jetson`.

**NixOS:** Pixi needs the host GL libraries prepended **and** the host EGL drivers, NVIDIA's before Mesa's when it is installed. `nix_gl_env.sh` does both (launcher and Gazebo units). Put `nixGLIntel` (or another nixGL wrapper) on PATH, or rely on the `/run/opengl-driver/lib` fallback. **Do not set `LUCY_NIX_GL=0`**: Gazebo hangs on "requesting world names". Optional overrides (`LUCY_NIX_GL_WRAPPER`, `__EGL_VENDOR_LIBRARY_FILENAMES`, `GZ_IP`) are in `.env.example`.

### macOS

- `install.py` installs tmux with `pixi global install tmux` if it is missing.
- Pixi uses Cyclone DDS on macOS (`RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` in `pixi.toml`).

### Windows

Lucy.exe installs and launches, see [apps/windows](../apps/windows/README.md). `python Lucy.py` also works: it runs `install.py` when nothing is built, then lists the `pixi run` tasks. There is no TUI on Windows (no curses, no tmux).

Pixi resolves `win-64` on Intel/AMD and on Windows-on-ARM; `pixi.lock` has no `win-arm64`. Colcon uses `--merge-install` there.

Pixi runs Cyclone DDS on Windows too, pinned to loopback by `CYCLONEDDS_URI` in `pixi.toml`: Fast DDS took down every node at once there, and Cyclone's own localhost setting discovers nothing on Windows. `LUCY_DDS_LOCALHOST=0` drops the pin.

## Install from zero (`installer/install.sh`)

```bash
curl -fsSL https://lucy-robotics.com/install | sh                 # with the packages of the release
curl -fsSL https://lucy-robotics.com/install | sh -s -- --dev     # compiles all of Lucy
```

On Linux and macOS, into `./lucy`. The first one installs Pixi when it is missing, clones the latest release and downloads [its packages](#packages). Run it again to update. `--dev` clones Lucy (or updates that clone), then runs `install.py` with the arguments that follow.

- It installs the missing system tools (git and python3 for `--dev`): it shows the `sudo` command and asks first. Without a terminal (AI agent, script), it stops with the command to run. `LUCY_YES=1` lets it run `sudo`: `curl ... | LUCY_YES=1 sh`.
- `LUCY_DIR` changes the folder, `LUCY_BRANCH` the branch of `--dev`.
- The `lucy` command goes in `~/.local/bin` (`LUCY_BIN_DIR`), and starts the last Lucy installed.

## Install (`install.py`)

Pixi installs RoboStack Jazzy, `colcon build --symlink-install` builds every ROS package of the repo (`modules/core/`, `modules/addons/`, `modules/backends/`, `modules/drivers/`, `modules/robots/`; `apps/`, `tools/` and `control_panel/` carry a `COLCON_IGNORE`), and yarn sets up the control panel.

| Command | What it does |
|---------|--------------|
| `python3 install.py` | `pixi install`, colcon build, control panel |
| `python3 install.py --repair` | Wipe `build/`, `install/` and `log/`, re-lock Pixi, rebuild |
| `python3 install.py --skip-build` | `pixi install` only (CI) |
| `python3 install.py --developer` | Developer install (see above) |
| `python3 install.py --modules a,b` | Install only these modules (Core and dependencies are added) and save the choice |

**Modules.** A module is anything you can install and remove: a folder holding a `module.toml`. The folder names it and the folder above gives its type: `modules/core/`, then `modules/backends/`, `modules/backends/hardware/firmwares/`, `modules/backends/hardware/drivers/`, `modules/drivers/`, `modules/addons/` and `modules/robots/`. A module inside another one's folder requires it. `module.toml` holds a `summary` of at most 60 characters, shown by `lucy list`. A robot's also holds a `name`, the one every interface shows; the folder name stays its id in commands, paths and config. It may hold:

```toml
summary = "rp2040 board driving Feetech servos."
requires = ["mcu_bridge", "pwm"]   # modules it needs besides core
[when.hardware]                    # what it needs once the hardware backend is installed too
requires = ["rp2040"]
[pixi.dependencies]                # Pixi tables (packages, tasks, activation) for pixi.toml
libudev = "*"
[e2e]                              # its E2E is ci/e2e.sh next to module.toml, on linux, linux-arm, macos, windows
platforms = ["linux"]
```

A PR runs the minimal E2E on the emulator with the modules it can break: those it changes, those that require them, and all of them when it changes a file outside the modules (`.github/scripts/ci_e2e_plan.py`). It runs on Linux, plus Windows or macOS when the PR changes files of that platform. The `[e2e]` of a module runs on the PRs that change that module. A robot's also runs on the PRs that change `lucy` or an addon it requires: the robocar's starts Lucy with `launch_lucy.sh` and drives the emulated car with a gamepad from the control panel. The nightly runs everything on every platform, and each push to dev does the same without macOS.

You pick backends, robots and addons; firmwares and drivers follow the robots that need them on the hardware backend, so `lucy remove hardware` drops them too. `control_chain` stays as long as the hardware or MuJoCo backend does. `installer/default_modules.json` lists what the portal ticks by default. `python installer/gen_modules.py` turns them into the Pixi features and environments of `pixi.toml` and into [installer/modules.json](../installer/modules.json); a workspace test fails when either is stale. `--modules` saves the choice in `.lucy/config.json` and what it resolves to in `.lucy/installed.json` (both ignored by git), installs the smallest Pixi environment that holds it (`minimal`: core only; `default`: plus hardware and teleop_leader; `full`: everything, as for installs made without a choice), and builds only the chosen modules: colcon skips the other packages, and the panel bundle leaves out unselected addons (`LUCY_PANEL_MODULES=a,b yarn build` does the same by hand). Later runs keep the choice; a clone without one has every module. The `lucy` command (`installer/lucy_cli.py`, put in `~/.local/bin` by `install.py`) changes it with `lucy add <module>` and `lucy remove <module>`, which print what they install and remove, then [reload](architecture/lucyd.md) a running lucyd. The modules a user wrote or added by their Git address ([user_modules.py](../installer/user_modules.py), [module_commands.py](../installer/module_commands.py)) are not in the catalog: `.lucy/installed.json` holds them under `user`, so no tracked file changes, and they are always installed. `.lucy/config.json` can also be edited by hand: `{"modules": ["so_arm101_urdf", "teleop_hand"]}`, then `lucy install`.

`--update` is kept for older callers and does the same as the default install. `--build-only` (`lucy build`, **Rebuild** in Lucy.exe) only builds: no disk check, `pixi install` or macOS warm-up. Updating the code itself is `git pull --ff-only` (`lucy update` and the **Update** button of Lucy.exe do both).

**Task graph.** `run_flow` declares its steps as `Task(name, run, needs, when, interactive)` in `install.py` and runs them with `run_graph` ([installer/tasks.py](../installer/tasks.py)): a task starts once everything it `needs` is done, a task whose `when()` is false is skipped and its dependents still run, a cycle or an unknown need is a `TaskGraphError`. With one job the order is the declaration order, the historical one. With the live display (`LUCY_JOBS`, default `2`) the control panel branch (`panel_install`, `panel_build`) runs beside the ROS one (`firmware_setup`, `ros_build`); an `interactive` task (prompts, sudo, installers) always runs alone. The first failure kills the running commands, waits for the other tasks and re-raises the original exception. `LUCY_JOBS=1` forces the sequential mode; `--plain`, CI and a non-TTY are sequential whatever it says. Colcon's threads are not multiplied: one colcon build, one yarn. `colcon_prepare` (prune and `COLCON_DEFAULTS_FILE`) runs before both branches so that they never write `os.environ` concurrently. `yarn install` runs in `panel_install` and again through `panel-build`'s own `depends-on`: `--developer` has no `panel-build` but still needs the install. In `installer/progress.py` each task gets a `Lane` (`progress.lane()`), so several steps can be running at once, each with its own spinner and last lines; `Progress.cancel()` kills every running command and its children (own process group; commands read no stdin).

**Firmware.** Before the colcon build, install runs `pixi run firmware-setup` (rustup, `thumbv6m-none-eabi`, `elf2uf2-rs`). Colcon then builds the firmwares under [modules/backends/hardware/firmwares/](../modules/backends/hardware/firmwares) like any other package (`lucy_host`, `lucy_mcu_bridge`, `lucy_rp2040`), so an update never runs a stale bridge. Without the toolchain they are skipped with a CMake warning. Rebuild one with `pixi run firmware-build-host`, `firmware-build-mcu-bridge` or `firmware-build-rp2040` (which also builds mcu_bridge; its UF2 lands in `install/lucy_rp2040/share/lucy_rp2040/firmware/`). `pixi run firmware-test` runs `cargo test` per crate. Skip the toolchain with `LUCY_SKIP_FIRMWARE_SETUP=1`. Flashing an RP2040 needs `picotool` on `PATH`; it is not installed for you.

**Dependencies.** Do not use `rosdep`. Add dependencies to `pixi.toml`, see [pixi_setup.md](pixi_setup.md).

**RealSense** (optional, Linux only, not in Pixi): after a normal build, run `installer/build_local_realsense.sh` or `LUCY_BUILD_REALSENSE=1 python3 install.py`.

## Packages

`installer/install.sh` makes a light clone (one commit) that runs on conda packages, in `.lucy/packages`: one with the default modules, lucyd and the panel, and a small one for each other addon or robot with ROS code. Only what has no package, or what you changed since the release, is compiled over them ([packages.py](../installer/packages.py)). `python3 install.py` in that clone removes the packages and compiles everything, as CI and Windows do. [place.py](../installer/place.py) tells which of the two a clone does.

| In a clone with packages | What happens |
|---------|--------------|
| `lucy add robocar_urdf` | Downloads its package |
| `lucy add gazebo` | Has no package: downloads the compilers and Gazebo once, then compiles it |
| `lucy add mcu_bridge rp2040` | Compiles the firmware of the InMoov boards. Without it, this robot runs in simulation |
| `lucy` or `lucy build` after an edit | Compiles only the ROS packages, lucyd or the panel you changed |
| An edit of `pixi.toml` or `modules/core/msgs` | Everything depends on it: `lucy` says to run `python3 install.py` |
| `lucy update` | Goes to the commit of the next release and its packages, and keeps your modules and changes |

- `.lucy/packages` holds `pixi.toml`, `pixi.lock` and `commit`, the one the packages were built from. Its `default` environment holds a feature per picked module, plus `build` when something is compiled.
- The panel of the package holds the interface of every module and shows those of the installed ones. When one changed, [panel_build.py](../installer/prebuilt/panel_build.py) builds it again in `.lucy/panel`, with the Node of the environment `panel`. When the build fails, the panel stays as it was. `lucy dev` serves the sources with Vite, on the port after the panel's.
- `lucy-panel` serves the panel on `http://localhost:4004` (`PORT_CONTROL_PANEL`) and to the local network: anyone on it can take control.
- Configurations, calibration and the journal stay in `~/.local/share/lucy`. Poses stay in the browser, per address: keep the port of the panel.
- Linux often blocks the USB port of the arm: the installer and the panel say to run `lucy allow-usb` once, the only step that asks for a password.
- The modules you wrote or added by their Git address are in `modules/`, beside those of Lucy. One Lucy cannot read is left out with the reason. Their ROS code is compiled, their `[pixi]` packages are not installed.

Each release publishes the packages ([release.yml](../.github/workflows/release.yml)). To build and try them, from a commit that is on GitHub:

```bash
pixi run prebuilt-package                              # build/prebuilt/<platform>/lucy-*.conda
pixi run prebuilt-workspace https://<download folder>  # build/prebuilt/lucy-prebuilt.tar.gz, then upload it with the packages to that URL
LUCY_DIR=~/lucy-try LUCY_RELEASE=file://$PWD/build/prebuilt sh installer/install.sh   # the lucy command then starts this one
```

Recipe, build script and install manifest: [installer/prebuilt/](../installer/prebuilt).

## Launch

### 1. Control Center (recommended)

| Entry | Command |
|-------|---------|
| Launch screen | `lucy` or `python3 Lucy.py` |
| Direct | `launch_lucy.sh` |
| Windows | Lucy.exe |

| `launch_lucy.sh` flag | Purpose |
|-----------------------|---------|
| *(none)* | `--panel`, the simulated SO-ARM101 when no robot runs, then `lucy-tui`, which starts the last simulated robot instead: what `lucy` opens ([lucy_start.py](../installer/lucy_start.py)). Without a terminal, gives it back once started |
| `--panel` | lucyd (started in the background if not running, on free ports, log in `.lucy/lucyd.log`) + the control panel (`control_panel.session`, a target that keeps `control_panel.dev` up while robots stop), then prints its URL and exits. Start a robot from the panel's robot and backend menus |
| `--tui` | lucyd + `lucy-tui` in the terminal, without starting the control panel |
| `--legacy` | tmux + the Python Control Center (being replaced by `lucy-tui`); `LUCY_LAUNCHER=legacy` makes it the default. Emulator only: Gazebo and the hardware run under lucyd |
| `--headless <cmd>` | One-shot command (default: `ros2 doctor --report`) |
| `--shell` | Interactive dev shell (`pixi run shell`) |

`lucy` and `Lucy.py` stop before the launch screen when git, python3, pixi or tmux (not on Windows) is missing. They offer to install pixi and tmux first.

The panel starts robots from the toolbar over the 3D view, through lucyd. With no robot running, pick the backend in its menu, then the robot, which starts it; hardware is preselected only when no other backend is installed. While a robot runs, picking another robot or backend stops it first, then starts the new one. A robot that does not run on the current backend starts on the emulator. **Manage robots…** and **Manage backends…** open one window: pick a robot, it shows which backends are ready, missing (with **Install**) or not supported by this robot. The backend menu installs a missing backend too. **Manage addons** adds and removes addons. Where lucyd does not answer, as on a phone, these windows give the `lucy add|remove` command to run in a terminal. Nobody may control the robot meanwhile: a new addon restarts the panel. The Stop Lucy button stops the robots, then the panel; `./lucy` starts them again. lucyd keeps running, also when the browser closes: `lucy stop` stops everything.

`lucy-tui` has two tabs (Tab switches): **Launch** has the sections, names and keys of the old launcher: Backend, Robot, Control Interfaces and Tools. Space or Enter applies at once: it starts the [lucy targets](../modules/lucy/README.md) of the row, or stops them when it is ticked. One robot runs on one backend: picking another stops the first, then starts the new one, and the tools follow. A robot picked with nothing running starts on the last simulated backend (the emulator by default); the real robot starts from the Hardware row, which needs a robot picked before when several are installed, or by picking another robot while Hardware runs. Left and Right fold a section, `R` reloads. The control panel opens in the browser once it answers, except when it was already up, and `o` opens it again. The last robot that ran starts again on its backend when `lucy-tui` opens and none runs (kept in `.lucy/tui.json`), except on Hardware: the real robot never starts by itself. **Headless**, under Gazebo, runs the simulation without its window (kept in `.lucy/headless`). **Units** shows the tree of modules and their units, with each unit's type in a column on the right (Enter folds a module, `d` shows the dependencies). Templates are not listed: `p` picks the robot (shown in the title), and each template shows as its unit for that robot, under its short name (`rsp` for `rsp@inmoov_urdf`), with the state of that unit. `q` (also `x` on Launch) asks, then stops every unit and lucyd; `D` (also `d` on Launch) or Ctrl-C detaches: it leaves the TUI with lucyd and the robots running. `lucy-tui` needs a running lucyd: without one it prints an error and exits, and it closes when lucyd stops.

The legacy launcher wraps each pane in `pixi run`, forwards display and GL settings from `.env`, and sources `nix_gl_env.sh` for `ros2 launch`. Entries and options: [launcher_packages.md](launcher_packages.md).

### 2. Pixi tasks

Run in **separate terminals**. ROS tasks go through [launcher/scripts/pixi_lucy_launch.sh](../launcher/scripts/pixi_lucy_launch.sh).

| Task | What it starts |
|------|----------------|
| `pixi run core` | `lucy_bringup` on the emulator backend (lucy_api, config pipeline) |
| `pixi run rviz` | Core + RViz (`ros_gui` module) |
| `pixi run hardware` | Prints the lucyd command for the hardware backend and exits non-zero (it is not a `lucy_bringup` backend) |
| `pixi run control-panel` | Control panel (Vite dev server) |
| `pixi run rqt` | rqt (`ros_gui` module, needs core) |
| `pixi run lucy-cli` | `ros2 run lucy_cli tui` (needs core) |

The robot is `LUCY_ROBOT_PACKAGE` when set. Otherwise bringup takes the only robot package installed, or `inmoov_urdf` when there are several:

```bash
LUCY_ROBOT_PACKAGE=so_arm101_urdf pixi run core
```

### 3. lucyd (proof of concept)

`lucyd` runs the units each module declares in its `module.toml`; see [architecture/lucyd.md](architecture/lucyd.md).

```bash
pixi run lucyd                                                    # terminal 1, Ctrl-C stops every unit
pixi run lucy-tui                                                 # terminal 2: s start, x stop, r restart, d deps
pixi run lucyctl -- start emulator.robot@so_arm101_urdf --wait    # or from the command line
pixi run lucyctl -- start lucy.simulation@so_arm101_urdf:cube     # Gazebo, in modules/backends/gazebo/worlds/cube.sdf
pixi run lucyctl -- start ros_gui.rviz@so_arm101_urdf             # RViz on that robot
```

### Debug shell

```bash
pixi run shell          # or: launch_lucy.sh --shell
ros2 topic list
ros2 launch lucy_bringup lucy.launch.py rviz:=true
```

### Other tasks

| Action | Command |
|--------|---------|
| Rebuild what changed (installed modules and panel) | `pixi run build` |
| Rebuild the ROS packages only | `pixi run ros-build` |
| Rebuild every package | `pixi run -e full build` |
| Rebuild from scratch | `pixi run clean && pixi run build` |
| Clean build folders | `pixi run clean` |
| ROS doctor | `pixi run doctor` |

## Test

| What | Command | Tests live in |
|------|---------|---------------|
| Installer, launcher, CI and firmware scripts, doc links | `pixi run workspace-test` | `installer/tests`, `launcher/tests`, `.github/scripts/tests`, `modules/backends/hardware/scripts/tests`, `modules/drivers/control_chain/scripts/tests` |
| ROS packages | `pixi run test` | each package's `test/` |
| Firmware crates | `pixi run firmware-test` | each crate's `tests/` |
| Control panel | `yarn lint && yarn test` in `control_panel/` | `control_panel/test` |
| Generated module files are fresh | `pixi run python installer/gen_modules.py --check` | |

Pitfalls:

- Each Python test folder has its own `pytest.ini`: the RoboStack pytest plugins break plain pytest, and a root `pytest.ini` would also apply to the colcon packages. Run one folder with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pixi run pytest <folder> -p pytester -p python -p terminal`.
- After editing a `module.toml`, run `pixi run python installer/gen_modules.py` to regenerate `pixi.toml` and `installer/modules.json`.
- Scripts find the repo root as the first parent folder holding `pixi.toml`; keep that idiom when adding one, `installer/tests/test_repo_root.py` checks each.
- `install.py` points the `lucy` command at the clone it runs in, so a test install in another clone takes it over.

### `ros2 launch` arguments

`lucy_bringup` brings up lucy_api and the `/config/*` services. The backend is picked with the `backend:=` argument (`mode:=` is refused):

| Backend | Pixi | `ros2 launch lucy_bringup lucy.launch.py …` |
|---------|------|------|
| Emulator (default) | `pixi run core` | *(nothing)* or `backend:=emulator` |
| Emulator + RViz | `pixi run rviz` | `rviz:=true` |
| Gazebo | `pixi run lucyctl -- start lucy.simulation@<robot_package>` | `backend:=gazebo` is refused |
| Hardware | `pixi run hardware` (prints the lucyd command, exits non-zero) | `backend:=hardware` is refused |
| Another robot on the same network | `pixi run core -- domain_id:=3` | `domain_id:=3` |

- Hardware is not a `lucy_bringup` backend: `backend:=hardware` (`ros2 launch`, `--legacy`, `pixi run hardware`) is refused with the command to use, because calibration and the `require_calibrated` gate are lucyd units. Start the robot's lucyd unit: `pixi run lucyctl -- start <robot_package>.robot@<instance> --arg <robot_package>` (for example `so_arm101_urdf.robot@so1 --arg so_arm101_urdf`; `inmoov_urdf` declares its own `inmoov_urdf.robot@<instance>`; `inmoov_i2_urdf` declares no units yet, use the generic `hardware.robot@<instance> --arg inmoov_i2_urdf`). The bridge of a robot (`host` for USB-serial servos, `mcu_bridge` for microcontroller boards, named by `bridge:` in `config/control.launch.yaml`) is a unit of the robot module.
- Gazebo is not one either: `backend:=gazebo` is refused with `pixi run lucyctl -- start lucy.simulation@<robot_package>`.
- Known gap: `lucy_control_supervisor`'s `control_supervisor.launch.py` and `<robot> control.launch.py use_mock_hardware:=false` are not guarded; the supervisor has its own uncalibrated gate.
- `domain_id:=` (default `$ROS_DOMAIN_ID`, else `0`) sets `ROS_DOMAIN_ID` for every process of the launch. Give each robot its own domain; tools started beside it (`ros2 topic`, rqt, lucy-cli) need `ROS_DOMAIN_ID=<n>`. In the Control Center, the **ROS domain ID** row does this (see [launcher_packages.md](launcher_packages.md#ros-domain-id)).

### Control panel: SIMULATION ONLY + RELOAD

In **Configuration → ACTIVATE**, enable **SIMULATION ONLY** to run **VALIDATE → ACTIVATE → RELOAD** without BUILD/FLASH. The pipeline writes the emulator's ros2_control files and calls `/lucy_control/restart`. The hardware backend runs the same **RELOAD** after BUILD/FLASH.

**Gazebo:** RELOAD restarts `gazebo.stack@`, simulator included: the world starts over.

### Calibration and robot settings

Calibration and the active hardware config live in `~/.local/share/lucy/robots/<package>/hardware/`, shared by every install on the machine. Generated files go to `~/.cache/lucy`.

## Ports and environment

| Variable | Default | Purpose |
|----------|---------|---------|
| `DEV` | unset | `true`: developer install |
| `PORT_CONTROL_PANEL` | `4004` (+ instance number) | Host port of the control panel |
| `PORT_API` | `9180` (+ instance number) | Universal API (lucy_api), proxied by Vite at `/api` |
| `LUCY_ROBOT_PACKAGE` | see above | Robot package for the `pixi run` tasks |
| `LUCY_NO_OPEN` | unset | `1`: the launcher does not open the control panel in the browser (`lucy --no-open`) |
| `LUCY_NIX_GL` | `auto` | `0` skips the host GL prepend (**breaks Gazebo on NixOS**) |
| `LUCY_NIX_GL_WRAPPER` | auto | `nixGLIntel`, `nixGLDefault` or `nixGL` |

Vite proxies `/api` to lucy_api on `127.0.0.1:9180`. The launcher sets the `LUCY_LCP_*` variables for the panel URL, see [launch_lucy.sh](../launch_lucy.sh).

## More

| Document | Contents |
|----------|----------|
| [architecture/README.md](architecture/README.md) | Architecture index and diagrams |
| [adding_robot_packages.md](adding_robot_packages.md) | Add a robot |
| [adding_hardware.md](adding_hardware.md) | Add a motor or a board |
| [adding_addons.md](adding_addons.md) | Create an addon |
| [launcher_packages.md](launcher_packages.md) | Control Center entries |
| [pixi_setup.md](pixi_setup.md) | Pixi and RoboStack dependencies, lock workflow |
| [HARDWARE_CHEATSHEET.md](HARDWARE_CHEATSHEET.md) | Flashing and running the bridges by hand |
| [modules/core/DEVELOPER.md](core/DEVELOPER.md) | Core packages: bringup, ros2_control, tests |
| [modules/backends/hardware/docs/ROS2_CONTROL.md](../modules/backends/hardware/docs/ROS2_CONTROL.md) | ros2_control in Lucy |
| [modules/robots/inmoov_urdf](../modules/robots/inmoov_urdf/docs/DEVELOPER.md), [modules/robots/inmoov_i2_urdf](../modules/robots/inmoov_i2_urdf/docs/DEVELOPER.md), [modules/robots/so_arm101_urdf](../modules/robots/so_arm101_urdf/docs/DEVELOPER.md) | Robot packages |
