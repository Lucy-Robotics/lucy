# inmoov_urdf

ROS 2 **Jazzy** package with the **InMoov-derived** robot description used by Lucy: **URDF/xacro**, **GLB meshes**, **ros2_control** blocks, **Gazebo (gz-sim) physics**, an **RViz** layout, and **launch files** for ros2_control + RViz / Gazebo.

The web control panel (lucy_api + `/config/*` services) is **not** started from here: use `lucy_bringup` (`lucy.launch.py` or `web_ros_api.launch.py`, in [`modules/core/bringup`](../../core/bringup/README.md)).

> Historical name: `package.xml` is `inmoov_urdf` but the content is the InMoov-style description used by Lucy.

## Package layout

```text
inmoov_urdf/
├── package.xml              # ROS package: inmoov_urdf
├── CMakeLists.txt           # Installs launch/, config/, description/, docs/, worlds/
├── docs/                    # Developer + hardware docs (see Documentation map)
├── launch/
│   ├── control.launch.py        # ros2_control + spawners (hardware backend)
│   ├── gazebo.launch.py         # gz-sim + ros2_control + optional RViz
│   ├── joint_preview.launch.py  # robot_state_publisher + joint_state_publisher_gui + RViz
│   ├── rviz.launch.py           # RViz2 only (used by lucy_bringup)
│   └── rviz_standalone.launch.py # RViz2 only (manual second-terminal use)
├── config/
│   ├── control.launch.yaml      # defaults for control.launch.py
│   ├── robot_definition.yaml    # boards, actuators, sensors (no physical limits); seeds active.yaml
│   └── inmoov_rviz.rviz         # RViz layout (visual + collision overlay)
├── description/
│   ├── urdf/inmoov.urdf.xacro                    # top-level entry
│   ├── robot_description/
│   │   ├── urdf/properties.xacro                 # model_scale
│   │   ├── urdf/robot_description.urdf.xacro     # links, joints, visuals, collisions, materials
│   │   └── meshes/dae/{full,light}/*.dae.glb     # 290 compressed GLBs per level (visual + collision)
│   └── gazebo/
│       └── inmoov_gazebo_physics.xacro           # static / friction / self_collide (sim only)
├── worlds/default.sdf       # minimal world used by gazebo.launch.py
├── scripts/                 # inject_collisions.py, autocalibrate_joint_limits.py, scale_xacro_origins.py
└── test/                    # pytest suite (xacro smoke, YAML, collisions, joint limits)
```

**Per-robot state** lives outside the package: the active preset (single source of truth, limits
entered in the control panel) in `~/.local/share/lucy/robots/inmoov_urdf/hardware/active.yaml`, and the
generated ros2_control xacro, controllers, Gazebo plugin and bridge map in
`~/.cache/lucy/robots/inmoov_urdf/generated/`. Launches regenerate the cache when `active.yaml` changes.

**Install**: `launch/`, `config/`, `description/`, `docs/`, `worlds/` install to `share/inmoov_urdf/`. The combo launches resolve defaults from `get_package_share_directory("inmoov_urdf")`; override only for custom trees.

**Meshes:** the xacro names `meshes/dae/<part>.dae`; the repository holds only the compressed GLBs beside them (`full/` and `light/`). The control panel's 3D view loads them. RViz and the Gazebo backend use the original DAE, downloaded on first use from the archive in `config/sim_meshes.yaml`.

## Relationship to `modules/core/`

This package is the robot description and its entry launches (no lucy_api). Bringup, the `LucySystemHardware` plugin and the config pipeline are in [`modules/core/`](../../core/README.md). There is **no** `package.xml` dependency on `lucy_ros2_control_hardware` (it would create a colcon cycle); both are built from this repository.

## Build

Dependencies come from Pixi (do not use `rosdep`). From the repository root:

```bash
python3 install.py     # first time: Pixi env and full build
pixi run shell                   # ROS shell with the workspace overlay
colcon build --symlink-install --packages-select inmoov_urdf lucy_ros2_control_hardware
```

The auto-cal script also needs **PyBullet** (`pip install -r modules/robots/inmoov_urdf/scripts/requirements.txt`), and the original DAE meshes (see [docs/DEVELOPER.md](docs/DEVELOPER.md#73-joint-limits-auto-cal-collision-bound-envelope)).

`--symlink-install` lets edits to `description/`, `launch/`, `config/`, and `scripts/` be picked up on the next `ros2 launch` without rebuilding. Re-run `colcon build` only after touching `CMakeLists.txt`, `package.xml`, or `test/`.

## Quick launches

```bash
# URDF preview with sliders + RViz (no hardware, no controllers)
ros2 launch inmoov_urdf joint_preview.launch.py

# Hardware backend: ros2_control + controllers (RViz in another terminal)
ros2 launch inmoov_urdf control.launch.py
ros2 launch inmoov_urdf rviz_standalone.launch.py

# gz-sim + ros2_control + optional RViz
ros2 launch inmoov_urdf gazebo.launch.py                  # GUI
ros2 launch inmoov_urdf gazebo.launch.py headless:=true   # server-only, EGL render
ros2 launch inmoov_urdf gazebo.launch.py start_rviz:=true # spawn RViz too

# Full stack (lucy_api + web panel), from lucy_bringup
ros2 launch lucy_bringup lucy.launch.py rviz:=true
ros2 launch lucy_bringup lucy.launch.py backend:=gazebo
```

Common arguments:

| Launch | Arg | Default | Notes |
|--------|-----|---------|-------|
| `control.launch.py` | `urdf_path`, `base_path`, `controllers_yaml`, `use_mock_hardware` | from `config/control.launch.yaml` | `use_mock_hardware:=true` keeps `LucySystemHardware` but sets `publish_actuators:=false` so URDF clamping is enforced without micro-ROS publishing. |
| `gazebo.launch.py` | `urdf_path`, `base_path`, `controllers_yaml`, `headless`, `start_rviz` | package share | `headless:=true` runs `gz sim -s -r --headless-rendering`. |
| `rviz_standalone.launch.py` | `rviz_config`, `use_sim_time` | `config/inmoov_rviz.rviz`, `false` | Use when `/robot_description` + `/joint_states` already exist. |
| `joint_preview.launch.py` | `jsp_gui` | `true` | `false` hides sliders so an external publisher can drive `/joint_states`. |

## Standalone xacro → URDF

Tools that cannot consume xacro (Isaac Sim, offline MoveIt pipelines, the LCP exporter, …):

```bash
ros2 run xacro xacro description/urdf/inmoov.urdf.xacro \
    base_path:=$(pwd)/description \
    use_gazebo_sim:=false \
  | sed 's|file://[^ "]*meshes/dae/\([^"]*\)|meshes/dae/\1|g' \
  > /tmp/robot_description.urdf
```

| Argument | Default | Purpose |
|----------|---------|---------|
| `base_path` | `.` | Parent of `robot_description/`; the xacro appends `/robot_description/meshes/dae`. |
| `use_gazebo_sim` | `false` | `true` enables `gz_ros2_control` plugin + Gazebo physics overrides. |
| `use_mock_hardware` | `false` | `true` keeps `LucySystemHardware` but disables the micro-ROS actuator publisher (URDF clamping still runs). |

`model_scale` is **not** a launch arg: it is a single xacro property in [`description/robot_description/urdf/properties.xacro`](description/robot_description/urdf/properties.xacro) (current value `0.1196`, targets a measured crown height of 1.80 m). The flat URDF is **not** committed; regenerate on demand when needed.

## Tests and CI

```bash
colcon build --symlink-install --packages-select inmoov_urdf lucy_ros2_control_hardware \
  --cmake-args -DBUILD_TESTING=ON
colcon test --packages-select inmoov_urdf --event-handlers console_direct+
colcon test-result --verbose
```

Local coverage (needs `python3-pytest-cov`):

```bash
mkdir -p build/coverage_reports build/coverage_html
python3 -m pytest modules/robots/inmoov_urdf/test/ \
  --cov=modules/robots/inmoov_urdf/launch --cov=modules/robots/inmoov_urdf/test \
  --cov-report=term-missing \
  --cov-report=xml:build/coverage_reports/inmoov_urdf.xml \
  --cov-report=html:build/coverage_html/inmoov_urdf
```

The repository CI (`.github/workflows/ci.yml`) runs these tests when `modules/robots/` changes.

## Documentation map

| Doc | Content |
|-----|---------|
| This file | Package scope, build, launches, integration points |
| [**`docs/DEVELOPER.md`**](docs/DEVELOPER.md) | **Editing the URDF**, calibration workflow (collisions + joint limits), xacro architecture, scripts, extension checklist |
| [`docs/hardware_mapping.md`](docs/hardware_mapping.md) | Schema for `config/robot_definition.yaml` and the active preset (boards, actuators, calibration fields) |
| [`docs/inmoov_i2.md`](docs/inmoov_i2.md) | i1 (current) vs i2 head/expression actuators, YAML appendix |
| [`modules/core/README.md`](../../core/README.md) | Lucy bringup, hardware plugin, config pipeline |
| [Repository README](../../../README.md) | Install, launch, robot selection |

## License and assets

- **InMoov-derived** meshes: CC BY-NC 4.0 (Gael Langevin / InMoov), see [`description/robot_description/LICENSE-ASSETS.md`](description/robot_description/LICENSE-ASSETS.md).
- **Package code** (launch, xacro, CMake, scripts): **GPL-3.0** per `package.xml`.

## Maintainer

Lucy Robotics Team, `contact@lucy-robotics.com`.
