# robots

ROS 2 Jazzy description packages: `inmoov_urdf`, `inmoov_i2_urdf` and `so_arm101_urdf`. Each holds xacro, meshes, robot definition and launch files. `thais_urdf` is not in this repo.

## Commands

colcon runs the package tests inside the `full` pixi environment. CI runs:

```sh
pixi run -e full firmware-setup
pixi run -e full build
pixi run -e full test-only
```

Meshes are converted by `tools/mesh_tools`. CI runs its tests with `npm ci` and `npm test` in that folder. The `pixi run robot-glb <robot>` task needs the original DAE, STL or OBJ files, which are not committed.

## Layout

- `<robot>/description`: xacro entry and robot parts, meshes; `inmoov_i2_urdf` also has `ros2_control`
- `<robot>/description/robot_description/meshes`: STL files and their `full/` and `light/` GLB copies
- `<robot>/config`: `control.launch.yaml`, `gamepad.yaml` (what a gamepad does on the robot), RViz layout, and `robot_definition.yaml` (not in `inmoov_i2_urdf`)
- `<robot>/config/hardware`: hardware YAML, calibration profile (`inmoov_i2_urdf` has `active.yaml` and `configs`)
- `<robot>/module.toml`: module manifest, read by the installer tools
- `<robot>/gazebo`: physics tags, camera pose and physics engine for the Gazebo backend
- `<robot>/launch`: `control`, `joint_preview`, `rviz`, `rviz_standalone`
- `<robot>/test`: pytest files run by colcon, with `xacro_helper.py`
- `<robot>/scripts`: helpers (`inmoov_urdf`, `so_arm101_urdf`)

## Always

- Never move, torque-enable or take control of a real robot. Every `control.launch.py` declares `use_mock_hardware` with default `false`, which means real hardware. Always pass `use_mock_hardware:=true`.
- `so_arm101_urdf/CMakeLists.txt` excludes the uncrustify and cppcheck linters, and flake8 reads the package `ament_flake8.ini`.
- A mesh change comes with its regenerated GLB files in `full/` and `light/`.
- The package name, joint names, `config/control.launch.yaml`, `robot_definition.yaml` and the hardware YAML are read by `modules/core`, `modules/backends`, `launcher` and `control_panel`. Run `git grep` across the repo before changing one.
- Per-arm state lives in `~/.local/share/lucy` and generated files in `~/.cache/lucy`. Commit neither.
- `module.toml` is part of the `ros` and `workspace` CI filters. Check `pixi.toml` and `installer` when you edit it.
