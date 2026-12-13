# inmoov_i2_urdf

ROS 2 **Jazzy** package with the **InMoov-derived** robot description used by Lucy: **URDF/xacro**, **GLB meshes** (InMoov i2 model, converted from OBJ/STL), **ros2_control** blocks, **Gazebo (gz-sim) physics**, an **RViz** layout, and **launch files** for ros2_control + RViz / Gazebo.

The web control panel (rosbridge + `/config/*` services) is **not** started from here: use `lucy_bringup` (`lucy.launch.py` or `web_ros_api.launch.py`, in [`modules/core/bringup`](../../core/bringup/README.md)).

> Forked from [`inmoov_urdf`](../inmoov_urdf/README.md) (InMoov i1) to carry the i2 model as its own robot package (`robot_package:=inmoov_i2_urdf`).
>
> The i2 model (URDF/xacro, meshes, joint limits) is the work of **Artur Fedjukevits**, vendored from [Artur-Fedjukevits/inmoov_ros2](https://github.com/Artur-Fedjukevits/inmoov_ros2/tree/main/src/inmoov_description) (`src/inmoov_description`).

## Package layout

```text
inmoov_i2_urdf/
├── package.xml              # ROS package: inmoov_i2_urdf
├── CMakeLists.txt           # Installs launch/, config/, description/, docs/, worlds/
├── docs/                    # Developer + hardware docs (see Documentation map)
├── launch/
│   ├── control.launch.py        # ros2_control + spawners (hardware backend)
│   ├── gazebo.launch.py         # gz-sim + ros2_control + optional RViz
│   ├── joint_preview.launch.py  # robot_state_publisher + joint_state_publisher_gui + RViz
│   ├── rviz.launch.py           # RViz2 only (used by lucy_bringup)
│   └── rviz_standalone.launch.py # RViz2 only (manual second-terminal use)
├── config/
│   ├── controllers.yaml         # controller_manager + named controllers
│   ├── control.launch.yaml      # defaults for control.launch.py
│   ├── inmoov_rviz.rviz         # RViz layout (visual + collision overlay)
│   └── hardware/
│       ├── active.yaml          # single source of truth for the live mapping
│       ├── active_meta.yaml     # which preset is active + flash metadata
│       └── configs/             # named presets (default / sim / dated snapshots)
├── description/
│   ├── urdf/inmoov.urdf.xacro                    # top-level entry
│   ├── robot_description/
│   │   ├── urdf/properties.xacro                 # model_scale
│   │   ├── urdf/robot_description.urdf.xacro     # links, joints, visuals, collisions, materials
│   │   └── meshes/{full,light}/*.glb              # compressed GLBs of the i2 visual OBJ + collision STL meshes (CC BY-NC, see LICENSE-ASSETS.md)
│   ├── ros2_control/
│   │   └── inmoov_ros2_control.xacro             # hardware interfaces (hardware, emulator)
│   └── gazebo/
│       ├── inmoov_gazebo_physics.xacro           # static / friction / self_collide (sim only)
│       ├── gazebo.xacro                          # generated gz_ros2_control plugin + camera sensors (sim only)
│       └── gazebo_bridge.yaml                    # generated ros_gz_bridge topic map (sim only)
├── worlds/default.sdf       # minimal world used by gazebo.launch.py
└── test/                    # pytest suite (xacro smoke, YAML, collisions, joint limits)
```

**Install**: `launch/`, `config/`, `description/`, `docs/`, `worlds/` install to `share/inmoov_i2_urdf/`. The combo launches resolve defaults from `get_package_share_directory("inmoov_i2_urdf")`; override only for custom trees.

**Meshes:** the xacro names `meshes/<part>.obj` and `.stl`; the repository holds only the compressed GLBs (`meshes/full/` and `meshes/light/`, `<part>.obj.glb`). The control panel's 3D view loads them. RViz and the Gazebo backend show no meshes for now.

## Relationship to `modules/core/`

This package is the robot description and its entry launches (no rosbridge). Bringup, the `LucySystemHardware` plugin and the config pipeline are in [`modules/core/`](../../core/README.md). There is **no** `package.xml` dependency on `lucy_ros2_control` (it would create a colcon cycle); both are built from this repository.

## Build

Dependencies come from Pixi (do not use `rosdep`). From the repository root:

```bash
python3 workspace/install.py     # first time: Pixi env and full build
pixi run shell                   # ROS shell with the workspace overlay
colcon build --symlink-install --packages-select inmoov_i2_urdf lucy_ros2_control
```

`--symlink-install` lets edits to `description/`, `launch/` and `config/` be picked up on the next `ros2 launch` without rebuilding. Re-run `colcon build` only after touching `CMakeLists.txt`, `package.xml`, or `test/`.

## Quick launches

```bash
# URDF preview with sliders + RViz (no hardware, no controllers)
ros2 launch inmoov_i2_urdf joint_preview.launch.py

# Hardware backend: ros2_control + controllers (RViz in another terminal)
ros2 launch inmoov_i2_urdf control.launch.py
ros2 launch inmoov_i2_urdf rviz_standalone.launch.py

# gz-sim + ros2_control + optional RViz
ros2 launch inmoov_i2_urdf gazebo.launch.py                  # GUI
ros2 launch inmoov_i2_urdf gazebo.launch.py headless:=true   # server-only, EGL render

# Full stack (rosbridge + web panel), from lucy_bringup: emulator, then Gazebo backend
ros2 launch lucy_bringup lucy.launch.py robot_package:=inmoov_i2_urdf rviz:=true
ros2 launch lucy_bringup lucy.launch.py robot_package:=inmoov_i2_urdf backend:=gazebo
```

Common arguments:

| Launch | Arg | Default | Notes |
|--------|-----|---------|-------|
| `control.launch.py` | `urdf_path`, `base_path`, `controllers_yaml`, `use_mock_hardware` | from `config/control.launch.yaml` | `use_mock_hardware:=true` keeps `LucySystemHardware` but sets `publish_actuators:=false` so URDF clamping is enforced without micro-ROS publishing. |
| `gazebo.launch.py` | `urdf_path`, `base_path`, `controllers_yaml`, `headless` | package share | `headless:=true` runs `gz sim -s -r --headless-rendering`. |
| `rviz_standalone.launch.py` | `rviz_config`, `use_sim_time` | `config/inmoov_rviz.rviz`, `false` | Use when `/robot_description` + `/joint_states` already exist. |
| `joint_preview.launch.py` | `jsp_gui` | `true` | `false` hides sliders so an external publisher can drive `/joint_states`. |

## Standalone xacro → URDF

Tools that cannot consume xacro (Isaac Sim, offline MoveIt pipelines, the LCP exporter, …):

```bash
ros2 run xacro xacro description/urdf/inmoov.urdf.xacro \
    base_path:=$(pwd)/description \
    use_gazebo_sim:=false \
  | sed 's|file://[^ "]*meshes/\([^"]*\)|meshes/\1|g' \
  > /tmp/robot_description.urdf
```

| Argument | Default | Purpose |
|----------|---------|---------|
| `base_path` | `.` | Parent of `robot_description/`; the xacro appends `/robot_description/meshes`. |
| `use_gazebo_sim` | `false` | `true` enables `gz_ros2_control` plugin + Gazebo physics overrides. |
| `use_mock_hardware` | `false` | `true` keeps `LucySystemHardware` but disables the micro-ROS actuator publisher (URDF clamping still runs). |

`model_scale` is **not** a launch arg: it is a single xacro property in [`description/robot_description/urdf/properties.xacro`](description/robot_description/urdf/properties.xacro) (current value `0.10604`, a measured crown height of 1.81 m). The flat URDF is **not** committed; regenerate on demand when needed.

## Tests and CI

```bash
colcon build --symlink-install --packages-select inmoov_i2_urdf lucy_ros2_control \
  --cmake-args -DBUILD_TESTING=ON
colcon test --packages-select inmoov_i2_urdf --event-handlers console_direct+
colcon test-result --verbose
```

Local coverage (needs `python3-pytest-cov`):

```bash
mkdir -p build/coverage_reports build/coverage_html
python3 -m pytest modules/robots/inmoov_i2_urdf/test/ \
  --cov=modules/robots/inmoov_i2_urdf/launch --cov=modules/robots/inmoov_i2_urdf/test \
  --cov-report=term-missing \
  --cov-report=xml:build/coverage_reports/inmoov_i2_urdf.xml \
  --cov-report=html:build/coverage_html/inmoov_i2_urdf
```

The repository CI (`.github/workflows/ci.yml`) runs these tests when `modules/robots/` changes.

## Documentation map

| Doc | Content |
|-----|---------|
| This file | Package scope, build, launches, integration points |
| [**`docs/DEVELOPER.md`**](docs/DEVELOPER.md) | **Editing the URDF**, calibration workflow (collisions + joint limits), xacro architecture, scripts, extension checklist |
| [`docs/hardware_mapping.md`](docs/hardware_mapping.md) | Schema for `config/hardware/active.yaml` (boards, actuators, calibration fields) |
| [`docs/inmoov_i2.md`](docs/inmoov_i2.md) | i2 model source, boards and wiring |
| [`modules/core/README.md`](../../core/README.md) | Lucy bringup, hardware plugin, config pipeline |
| [Repository README](../../../README.md) | Install, launch, robot selection |

## License and assets

- **InMoov-derived** meshes and lineage: CC BY-NC 4.0 (Gael Langevin / InMoov), see [`description/robot_description/LICENSE-ASSETS.md`](description/robot_description/LICENSE-ASSETS.md).
- **i2 model and meshes:** Artur Fedjukevits, [Artur-Fedjukevits/inmoov_ros2](https://github.com/Artur-Fedjukevits/inmoov_ros2/tree/main/src/inmoov_description) (GPL-3.0 code, CC BY-NC 4.0 meshes, see `description/robot_description/LICENSE-ASSETS.md`).
- **Package code** (launch, xacro, CMake, scripts): **GPL-3.0** per `package.xml`.

## Maintainer

Lucy Robotics Team, `contact@lucy-robotics.com`.
