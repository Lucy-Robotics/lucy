# Adding a robot to Lucy

A robot is a ROS package under `modules/robots/` plus an entry in the Control Center config. Use [so_arm101_urdf](../modules/robots/so_arm101_urdf) as the minimal reference and [inmoov_urdf](../modules/robots/inmoov_urdf) for a full humanoid.

Related: [developer_lucy_packages.md](developer_lucy_packages.md), [launcher_packages.md](launcher_packages.md), [pixi_setup.md](pixi_setup.md).

## 1. What Lucy expects

Bringup lists every installed package with a `launch/control.launch.py` and a `description/` folder as a robot package, selectable with `robot_package:=…`.

| File | Purpose |
|------|---------|
| `launch/control.launch.py` | Returns `control_launch_description(package, package_root)`, plus what the robot adds |
| `description/` | Xacro tree and meshes |
| `config/control.launch.yaml` | `urdf_path`, `base_path` and, for the hardware backend, `bridge` (`host` or `mcu_bridge`) |
| `config/robot_definition.yaml` | Boards, actuators, sensors, cameras and firmware: the robot's wiring, without calibration |

Recommended: `gazebo.launch.py`, `joint_preview.launch.py`, `rviz.launch.py`, an RViz config, `worlds/default.sdf`, a xacro smoke test and `docs/DEVELOPER.md`.

`control`, `rviz`, `rviz_standalone` and `joint_preview` each call the function of the same name in `lucy_control_supervisor.robot_launch` (`modules/core/supervisor`). Copy them from `so_arm101_urdf`.

`gazebo.launch.py` only calls `gazebo_launch_description(package, urdf, ros2_control_xacro, entity)` from `lucy_gazebo.launch_description` (`modules/backends/gazebo`). Do **not** list `lucy_gazebo` in the robot's `package.xml`: colcon would then refuse to build the robot without the `gazebo` module.

Nothing generated is committed. At launch, Lucy seeds `~/.local/share/lucy/robots/<package>/hardware/active.yaml` from `robot_definition.yaml` (calibration then writes the limits there) and generates the ros2_control xacro, `controllers.yaml` and the Gazebo files into `~/.cache/lucy/robots/<package>/generated/`.

## 2. Layout

```text
modules/robots/my_robot_urdf/
├── package.xml
├── CMakeLists.txt
├── description/
│   ├── urdf/<entry>.urdf.xacro                 # sole entry point
│   ├── robot_description/
│   │   ├── LICENSE-ASSETS.md                   # mesh license
│   │   ├── urdf/properties.xacro
│   │   ├── urdf/robot_description.urdf.xacro
│   │   └── meshes/<format>/{full,light}/*.glb
│   └── gazebo/<name>_gazebo_physics.xacro       # hand-written
├── launch/
│   ├── control.launch.py
│   ├── gazebo.launch.py
│   ├── joint_preview.launch.py
│   ├── rviz.launch.py
│   └── rviz_standalone.launch.py
├── config/
│   ├── control.launch.yaml
│   ├── robot_definition.yaml
│   └── <name>_rviz.rviz
├── worlds/default.sdf
├── docs/DEVELOPER.md
└── test/test_xacro_smoke.py
```

**CMake:** install `launch`, `config`, `description`, `docs` and `worlds` to `share/<package>/`.

**package.xml:** copy `so_arm101_urdf`'s. Keep `lucy_control_supervisor`, `lucy_calibration`, `lucy_config_generator` and `lucy_config_store` as `exec_depend`. Do **not** add `lucy_ros2_control_hardware` (dependency cycle).

## 3. Steps

### 3.1 Description

1. Pick an entry xacro (for example `description/urdf/my_robot.urdf.xacro`) and set `urdf_path` in `config/control.launch.yaml` to it.
2. Follow the include pattern of the reference packages: `properties.xacro`, `robot_description.urdf.xacro`, then the generated ros2_control xacro, or the physics and generated Gazebo xacro when `use_gazebo_sim` is set.
3. Resolve meshes with `file://$(arg base_path)/robot_description/meshes/...` (launch files pass an absolute `base_path`).
4. Drop ROS 1 `<transmission>` blocks; ros2_control replaces them.
5. Keep joint names stable: they must match `robot_definition.yaml`.
6. Declare capabilities with a `<lucy_capabilities>` child of `<robot>` in the entry xacro:
   ```xml
   <lucy_capabilities effort_feedback="false"/>
   ```
   With `effort_feedback="false"` the control panel hides the effort HEATMAP and ARROWS views. It defaults to `true`.
   A robot that drives around adds `mobile="true"`: the 3D view then shows a floor grid without edges and a FOLLOW camera button, on by default, that keeps the robot in view as it drives.

### 3.2 Meshes

The repo holds compressed GLBs only: `full/` and `light/` variants per mesh, served to the control panel. Convert your originals with [tools/mesh_tools](../tools/mesh_tools/README.md) where they live, and commit only the GLBs. Put the mesh license in `description/robot_description/LICENSE-ASSETS.md`.

RViz and the Gazebo backend need the original files, which are not in the repo: publish them as an archive and list it in `config/sim_meshes.yaml` (url, sha256, size), they are downloaded on first use.

### 3.3 Robot definition

Write `config/robot_definition.yaml` (`version: 1`) from `so_arm101_urdf`'s:

- `robot_name`, `generated_files` basenames, `firmware` (`source_dir: backends/hardware`);
- `boards:` topics, controller, `board_class`, slot counts;
- `actuators:` one row per controlled URDF joint. `servo_type` must be `"180"`, `"270"` or `"300"`,
  and the optional `model` one from the driver's `actuators.yaml`, like [feetech](../modules/backends/hardware/drivers/feetech/actuators.yaml):
  below its `min_volts` on any servo, Lucy gives no control;
- `sensors:` and `cameras:` lists (may be empty).

Check it without launching:

```bash
pixi run shell
generate_config --help
```

or use Control Panel **VALIDATE → ACTIVATE → RELOAD** with the new robot selected.

### 3.3.1 Variant of an existing robot

A robot that differs from another one by a few values does not copy it. Its package holds `package.xml`, `CMakeLists.txt`, `module.toml` and
`config/robot_override.yaml`, like [so_arm101_7v4_urdf](../modules/robots/so_arm101_7v4_urdf):

```yaml
extends: so_arm101_urdf
actuators:
  "*":                # every actuator, or an actuator id
    model: sts3215/7v4_345
```

- The build merges it with the definition of the extended robot. It only changes existing keys: an unknown key or actuator id fails the build.
- A variant has no `robot_definition.yaml` of its own: the build writes it.
- `config`, `description`, `launch` and `worlds` come from the extended robot; a file at the same path in the variant replaces its own.
- Run `pixi run build` after a change in either package.
- `module.toml` requires the extended robot, and declares its own units with the same `exclusive` board.
- Calibration is kept per robot package. When only `model` differs, a calibrated preset can be copied from one to the other.

### 3.4 Launch files

Copy them from `so_arm101_urdf` and replace the package name, the entry xacro, the RViz config and the Gazebo entity name. `control.launch.py` forwards `urdf_path`, `base_path`, `controllers_yaml`, `use_mock_hardware` and `ros2_control_file` to `lucy_control_supervisor`.

### 3.5 Control Center entry

Add a modifier to [launcher/config/launcher_config.json](../launcher/config/launcher_config.json) (or to `launcher_config.json.local` while you iterate):

```json
{
  "id": "robot_my_robot",
  "name": "My Robot",
  "description": "(robot_package:=my_robot_urdf)",
  "type": "modifier",
  "dependencies": ["core"],
  "conflicts": ["robot_inmoov", "robot_so_arm101", "robot_inmoov_i2"],
  "command": "robot_package:=my_robot_urdf",
  "requires_pkg": "my_robot_urdf",
  "default_on": false
}
```

Add `robot_my_robot` to the `conflicts` of the other robot entries so only one robot is selected.

### 3.6 Build and check

```bash
pixi run build
LUCY_ROBOT_PACKAGE=my_robot_urdf pixi run core
pixi run shell              # then: ros2 launch my_robot_urdf joint_preview.launch.py
```

## 4. Joint-state feedback

`LucySystemHardware` is **open-loop** on PWM hardware: `read()` echoes the last command into `/joint_states`, so the control panel's blue dots follow the commands. Encoder feedback (bus read → `sensors/<board>` → `LucySystemHardware::read()`) is separate firmware and plugin work.

## 5. Checklist

- [ ] `package.xml` and `CMakeLists.txt` install the right folders
- [ ] The entry xacro expands for the emulator and Gazebo backends
- [ ] Joint names match across URDF and `robot_definition.yaml`
- [ ] Only GLB meshes, with `LICENSE-ASSETS.md`
- [ ] `joint_preview` and `pixi run core` work with the new robot
- [ ] Control Center entry and `conflicts` updated
- [ ] Xacro smoke test passes (`pixi run test`)
- [ ] No dependency on `lucy_ros2_control_hardware`

## 6. Troubleshooting

| Symptom | Likely cause |
|---------|--------------|
| `xacro` fails on a missing include | Wrong relative path from the entry xacro |
| Controller won't load | Joint name mismatch between URDF and `robot_definition.yaml` |
| Schema error on `servo_type` | Must be `180`, `270` or `300` |
| Bringup loads the wrong URDF | `urdf_path` missing or wrong in `config/control.launch.yaml` |
| "no robot definition to seed it from" | `config/robot_definition.yaml` missing, or the package not rebuilt |
| Blue dots stuck on the slider | Expected: open-loop command echo |
