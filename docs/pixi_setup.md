# Pixi + RoboStack setup

Lucy uses [Pixi](https://pixi.prefix.dev/) with the [RoboStack Jazzy](https://robostack.github.io/) channel for ROS 2 Jazzy dependencies. The ROS packages of the repo (`modules/core/`, `modules/addons/`, `modules/backends/`, `modules/robots/`) are built with **colcon** into `install/`; Pixi provides the base ROS environment and activation scripts.

## Do not use rosdep

**Do not run `rosdep install`** in this workspace. rosdep resolves system packages via apt and bypasses Pixi, which breaks the reproducible RoboStack environment.

Instead:

- Add missing ROS packages with `pixi add --feature ros ros-jazzy-<package>` (or edit `[feature.ros.dependencies]` in `pixi.toml`).
- A package that is not on RoboStack goes into the repo as source, in the folder that fits it.

## Dependency audit workflow

When adding or changing workspace packages:

1. Read `package.xml` / `CMakeLists.txt` for new `depend` / `find_package` entries.
2. Check whether RoboStack provides `ros-jazzy-<name>` on [prefix.dev/robostack-jazzy](https://prefix.dev/robostack-jazzy).
3. If available, add to `pixi.toml` under `[feature.ros.dependencies]`.
4. If not available, add its source to the repo.
5. Regenerate the lock and install:

```bash
pixi install          # updates pixi.lock for every platform in pixi.toml
```

`install.py` runs `pixi lock` automatically if `pixi.lock` is missing, then `pixi install`.

**Pixi 0.86.0** is the version CI tests and the installer installs (`curl -fsSL https://pixi.sh/install.sh | PIXI_VERSION=0.86.0 bash`); 0.85 is the minimum.

### Mutex pin

`ros2-distro-mutex = ">=0.21,<0.22"` in `pixi.toml` keeps all RoboStack packages on the same rebuild cycle ([RoboStack #125](https://github.com/RoboStack/ros-jazzy/issues/125)).

### Platform-specific deps

Use Pixi target tables in `pixi.toml`:

- `[target.linux]` - `libgl-devel`
- **tmux**: not a workspace dependency; `install.py` installs it with `pixi global install tmux` when missing
- `[feature.ros.target.osx-*]` - `pygraphviz`, Cyclone DDS RMW

## Build, launch, and activation

| Task | Command |
|------|---------|
| Install env | `pixi install` |
| Build workspace | `pixi run build` |
| Control panel deps | `pixi run panel-install` |
| Tests | `pixi run test` |
| ROS doctor | `pixi run doctor` |
| Dev shell (ROS CLI) | `pixi run shell` |

### Launch component tasks

Run in **separate terminals** (or use the Control Center, `python3 Lucy.py`). ROS stacks use [`launcher/scripts/pixi_lucy_launch.sh`](../launcher/scripts/pixi_lucy_launch.sh).

| Task | Command |
|------|---------|
| Core (emulator backend) | `pixi run core` |
| Hardware backend | `pixi run lucyctl -- start <robot_package>.robot@<instance> --arg <robot_package>` (`pixi run hardware` prints it) |
| Gazebo GUI | `pixi run gazebo` |
| Gazebo headless | `pixi run gazebo-headless` |
| Gazebo + RViz (`ros_gui` module) | `pixi run gazebo-rviz` |
| MuJoCo, with its window (`mujoco` module) | `pixi run mujoco` |
| MuJoCo headless | `pixi run mujoco-headless` |
| RViz (`ros_gui` module) | `pixi run rviz` |
| Control panel | `pixi run control-panel` |
| rqt (`ros_gui` module) | `pixi run rqt` |
| Lucy CLI | `pixi run lucy-cli` |

Robot package: `LUCY_ROBOT_PACKAGE=so_arm101_urdf pixi run gazebo-headless` (default: the only robot package installed, else `inmoov_urdf`).

See [`docs/developer_lucy_packages.md`](developer_lucy_packages.md#launch) for Control Center vs Pixi workflows and the debug shell.

Colcon uses `--symlink-install` on Linux/macOS and `--merge-install` on Windows (`pixi.toml` `[feature.build]` tasks).

Activation scripts (`install/setup.bash` or `install/setup.bat`) are wired via `[target.unix.activation]` / `[target.win.activation]` in `pixi.toml`, so `pixi run` and `pixi shell` automatically overlay the workspace. `GZ_SIM_SYSTEM_PLUGIN_PATH` points at conda Gazebo plugins. On **Linux**, `launcher/scripts/gz_rendering_env.sh` discovers ogre2 plugin/resource paths (version-agnostic).

On **Jetson**, also source [`launcher/scripts/nix_gl_env.sh`](../launcher/scripts/nix_gl_env.sh) (automatic for `pixi run gazebo*`, `rqt`, `lucy-cli`, and the launcher) so Tegra/NVIDIA GL libraries precede conda Mesa. Jetson detection is implemented in [`launcher/platform.py`](../launcher/platform.py); bash scripts source [`launcher/scripts/detect_jetson.sh`](../launcher/scripts/detect_jetson.sh).

## Lock refresh checklist

After editing `pixi.toml`:

```bash
pixi install
git add pixi.toml pixi.lock
```

Commit both files together so CI and other platforms stay in sync.

## Release builds (follow-up)

End-user **pre-built** packages via `pixi-build-ros` and conda channels are planned as a separate release workflow. See [`docs/pixi_release.md`](pixi_release.md).
