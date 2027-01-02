# Adding a robot to Lucy

## Your first robot

```bash
lucy new robot my_arm
lucy dev
```

The first command writes a small arm in `modules/robots/my_arm/` of your Lucy folder. Pick **My Arm** in the robot menu of the Control Panel. Then change a file and save it: the simulated robot restarts with it. Three files are enough:

| File | Holds |
|------|-------|
| `module.toml` | Its name in the Control Panel |
| `description/urdf/robot.urdf.xacro` | Its parts and joints |
| `config/robot_definition.yaml` | Its motors, one per joint that moves |

The rest of this page is for a robot that goes into Lucy itself, with Gazebo, RViz and its real motors.

## A robot of the Lucy repo

A robot is a ROS package under `modules/robots/` plus an entry in the Control Center config. Use [so_arm101_urdf](../modules/robots/so_arm101_urdf) as the minimal reference and [inmoov_urdf](../modules/robots/inmoov_urdf) for a full humanoid.

Related: [developer_lucy_packages.md](developer_lucy_packages.md), [launcher_packages.md](launcher_packages.md), [pixi_setup.md](pixi_setup.md).

## 1. What Lucy expects

Bringup lists every installed package with a `launch/control.launch.py` and a `description/` folder as a robot package, selectable with `robot_package:=…`.

| File | Purpose |
|------|---------|
| `module.toml` | `name`, the robot's name in every interface (required), and a `summary` |
| `launch/control.launch.py` | Returns `control_launch_description(package, package_root)`, plus what the robot adds |
| `description/` | Xacro tree and meshes |
| `config/control.launch.yaml` | `urdf_path`, `base_path` and, for the hardware backend, `bridge` (`host` or `mcu_bridge`) |
| `config/robot_definition.yaml` | Boards, actuators, sensors, cameras and firmware: the robot's wiring, without calibration |

Recommended: `gazebo/` (to run in Gazebo), `joint_preview.launch.py`, `rviz.launch.py`, an RViz config, a xacro smoke test and `docs/DEVELOPER.md`.

`control`, `rviz`, `rviz_standalone` and `joint_preview` each call the function of the same name in `lucy_control_supervisor.robot_launch` (`modules/core/supervisor`). Copy them from `so_arm101_urdf`.

Nothing generated is committed. At launch, Lucy seeds `~/.local/share/lucy/robots/<package>/hardware/active.yaml` from `robot_definition.yaml` (calibration then writes the limits there) and each backend generates its ros2_control xacro and `controllers.yaml` into `~/.cache/lucy/robots/<package>/<backend>/` (`emulator`, `hardware` or `gazebo`; MuJoCo shares the `hardware` one).

## 2. Layout

```text
modules/robots/my_robot_urdf/
├── module.toml
├── package.xml
├── CMakeLists.txt
├── description/
│   ├── urdf/<entry>.urdf.xacro                 # sole entry point
│   └── robot_description/
│       ├── LICENSE-ASSETS.md                   # mesh license
│       ├── urdf/properties.xacro
│       ├── urdf/robot_description.urdf.xacro
│       └── meshes/<format>/{full,light}/*.glb
├── gazebo/                                     # only to run in Gazebo
│   ├── physics.xacro
│   └── gazebo.yaml
├── launch/
│   ├── control.launch.py
│   ├── joint_preview.launch.py
│   ├── rviz.launch.py
│   └── rviz_standalone.launch.py
├── config/
│   ├── control.launch.yaml
│   ├── robot_definition.yaml
│   └── <name>_rviz.rviz
├── docs/DEVELOPER.md
└── test/test_xacro_smoke.py
```

**CMake:** install `launch`, `config`, `description`, `docs` and `gazebo` to `share/<package>/`.

**package.xml:** copy `so_arm101_urdf`'s. Keep `lucy_control_supervisor`, `lucy_calibration`, `lucy_config_generator` and `lucy_config_store` as `exec_depend`. Do **not** add `lucy_ros2_control_hardware` (dependency cycle).

## 3. Steps

### 3.1 Description

1. Pick an entry xacro (for example `description/urdf/my_robot.urdf.xacro`) and set `urdf_path` in `config/control.launch.yaml` to it.
2. Follow the include pattern of the reference packages: `properties.xacro`, `robot_description.urdf.xacro`, then the generated ros2_control xacro when `ros2_control_dir` is set. Without it the xacro is the bare description.
3. Resolve meshes with `file://$(arg base_path)/robot_description/meshes/...` (launch files pass an absolute `base_path`).
4. Drop ROS 1 `<transmission>` blocks; ros2_control replaces them.
5. Keep joint names stable: they must match `robot_definition.yaml`.
6. Declare capabilities with a `<lucy_capabilities>` child of `<robot>` in the entry xacro:
   ```xml
   <lucy_capabilities effort_feedback="false"/>
   ```
   With `effort_feedback="false"` the control panel hides the effort HEATMAP and ARROWS views. It defaults to `true`.
   A robot that drives around adds `mobile="true"`: the 3D view then shows a floor grid without edges and a FOLLOW camera button, on by default, that keeps the robot in view as it drives.
   A backend that runs the ros2_control plugin of the real robot adds `simulated="true"` to the URDF it writes: never declare it in the robot.
7. An arm names its tool center point (TCP), the point of its tool that works, with an empty link on a fixed joint and a `<lucy_tcp>` child of `<robot>` in the entry xacro. A robot with several tools adds one per tool:
   ```xml
   <link name="tcp"/>
   <joint name="gripper_to_tcp" type="fixed">
     <parent link="gripper"/>
     <child link="tcp"/>
     <origin xyz="0 0 -0.098" rpy="0 3.14159 0"/>
   </joint>
   <lucy_tcp name="gripper" link="tcp"/>
   ```
   Attach it to the part that stays still when the gripper opens. In MuJoCo, the joints that move beside it grip harder as their goal goes further past the contact.
8. Optional: declare a box to grab, in meters from the root link and in kilograms. Only MuJoCo reads it:
   ```xml
   <lucy_object name="cube" xyz="0.2 0 0.025" rpy="0 0 0.785" size="0.05 0.05 0.05" mass="0.04" mesh="objects/hollow_cube.stl"/>
   ```
   `rpy` and `mesh` are optional. `mesh` is an STL file of `description/`, drawn at the size of the box. Its contacts are the convex hulls of its eight octants: a tunnel through the center stays open for a finger.
9. Optional: give the angles, in radians, at which the joints start. Only MuJoCo reads it. The joints hold it until someone takes control. A joint left out starts at its default:
   ```xml
   <lucy_start_pose Pitch="0.273" Elbow="0.033" Wrist_Pitch="1.265" Jaw="1.745"/>
   ```
   In MuJoCo, **Reset** sends the joints there and puts the boxes back in place.

### 3.2 Meshes

The repo holds compressed GLBs only: `full/` and `light/` variants per mesh, served to the control panel. Convert your originals with [tools/mesh_tools](../tools/mesh_tools/README.md) where they live, and commit only the GLBs. Put the mesh license in `description/robot_description/LICENSE-ASSETS.md`.

RViz and the Gazebo and MuJoCo backends need the original files, which are not in the repo: publish them as an archive and list it in `config/sim_meshes.yaml` (url, sha256, size), they are downloaded on first use.

### 3.3 Robot definition

Write `config/robot_definition.yaml` (`version: 1`) from `so_arm101_urdf`'s:

- `robot_name`, `generated_files` basenames, `firmware` (`source_dir: backends/hardware`);
- `boards:` topics, controller, `board_class`, slot counts;
- `actuators:` one row per controlled URDF joint. `servo_type` must be `"180"`, `"270"` or `"300"`,
  and the optional `model` one from the driver's `actuators.yaml`, like [feetech](../modules/backends/hardware/drivers/feetech/actuators.yaml):
  below its `min_volts` on any servo, Lucy gives no control. It is the default: a user whose robot has other servos
  picks them in the panel, which writes them in the `fitted_actuators:` block of the preset;
- `sensors:` and `cameras:` lists (may be empty).

Check it without launching:

```bash
pixi run shell
python -m lucy_emulator.stack modules/robots/my_robot_urdf /tmp/my_robot   # robot.urdf, controllers.yaml
```

or use Control Panel **VALIDATE → ACTIVATE → RELOAD** with the new robot selected.

### 3.4 Launch files

Copy them from `so_arm101_urdf` and replace the package name, the entry xacro and the RViz config. `control.launch.py` forwards `urdf_path`, `base_path` and `use_mock_hardware` to `lucy_control_supervisor`.

### 3.5 Gamepad

`config/gamepad.yaml` lists what a gamepad does on this robot, for the [teleop_gamepad](../modules/addons/teleop_gamepad/README.md) addon. Without it, GAMEPAD says the robot has no gamepad controls. For a robot on wheels, with the values of [robocar_urdf](../modules/robots/robocar_urdf/config/gamepad.yaml):

```yaml
drive: {max_speed: 4.0, max_reverse: 0.8, boost_speed: 4.0, max_steering: 0.34}
actions:
  - {action: deadman, input: button, label: Deadman, hint: Hold to drive., required: true}
  - {action: throttle, input: axis, label: Throttle, hint: Forward and backward., required: true}
  - {action: steering, input: axis, label: Steering, hint: Left and right., required: true}
defaults: {deadman: 9, throttle: {axis: 1}, steering: {axis: 0}}
```

An arm has no `drive`: an action names the joint it moves and its speed with the stick full up or left, times `speed_scale` (0 to 1, which the user changes in GAMEPAD). A trigger counts as down, and a button as full up. With `released_at: max` and no speed, the joint goes straight where the trigger is instead: its upper limit once released, its lower one fully pressed (`min` is the other way round). `stop`, `slow` (an axis) and `fine` (a button) work on any arm.

To move the tool center point in a straight line instead, an action goes `along` an axis of the robot base: `mm_per_s` for a stick, `step_mm` for a button that moves it once per press. The panel turns these horizontal directions so that `forward`, the action of that name, goes away from the viewer of the 3D view. It then turns the joints of the arm that no other action names. `lowest_mm` is the height, in the frame of the root link, under which these actions never take the point. As in [so_arm101_urdf](../modules/robots/so_arm101_urdf/config/gamepad.yaml):

```yaml
speed_scale: 0.667
lowest_mm: 15
actions:
  - {action: deadman, input: button, label: Deadman, hint: Hold to move the arm., required: true}
  - {action: height, input: axis, label: Up and down, hint: Moves the gripper in a straight line., along: z, mm_per_s: 225}
  - {action: wrist_pitch, input: axis, label: Wrist pitch, hint: "Left: down, right: up.", joint: Wrist_Pitch, degrees_per_s: 90}
  - {action: jaw, input: axis, label: Jaw, hint: "A trigger: released, the jaw opens.", joint: Jaw, released_at: max}
defaults: {deadman: 9, height: {axis: 3, deadzone: 0.15}, wrist_pitch: {axis: 2, deadzone: 0.15}, jaw: {axis: 5}}
```

`label` and `hint` are shown in GAMEPAD, where the user rebinds each action. Buttons and axes are numbered as `game_controller_node` does, on every gamepad; `generic_defaults` may give other ones for a gamepad with an unknown layout.

### 3.6 Gazebo

The robot package has no launch file, world or plugin for Gazebo: `modules/backends/gazebo` owns them. The robot only provides two files, and without them lucyd refuses to simulate it:

- `gazebo/physics.xacro`: the links, joints and `<gazebo reference="…">` tags added to the description in the simulation only: friction, contact stiffness, `self_collide`, a base fixed to the world. MuJoCo reads only `self_collide` from it.
- `gazebo/gazebo.yaml`: `camera_pose: [x, y, z, roll, pitch, yaw]` of the external camera, and optionally `physics_engine`, a gz-physics plugin other than the default.

```bash
pixi run lucyctl -- start lucy.simulation@my_robot_urdf         # modules/backends/gazebo/worlds/default.sdf
pixi run lucyctl -- start lucy.simulation@my_robot_urdf:cube    # another world of that folder
```

A world is an SDF file of `modules/backends/gazebo/worlds`, available to every robot. Copy `default.sdf` to keep the world name `default`, the `camera` model and the physics plugin the backend relies on.

### 3.7 Control Center entry

Add a modifier to [launcher/config/launcher_config.json](../launcher/config/launcher_config.json) (or to `launcher_config.json.local` while you iterate):

```json
{
  "id": "robot_my_robot",
  "description": "(robot_package:=my_robot_urdf)",
  "type": "modifier",
  "dependencies": ["core"],
  "conflicts": ["robot_inmoov", "robot_so_arm101", "robot_inmoov_i2"],
  "command": "robot_package:=my_robot_urdf",
  "requires_pkg": "my_robot_urdf",
  "default_on": false
}
```

The entry has no `name`: the launcher takes it from the robot's `module.toml`. Add `robot_my_robot` to the `conflicts` of the other robot entries so only one robot is selected.

### 3.8 Build and check

```bash
pixi run build
LUCY_ROBOT_PACKAGE=my_robot_urdf pixi run core
pixi run shell              # then: ros2 launch my_robot_urdf joint_preview.launch.py
```

## 4. Joint-state feedback

`LucySystemHardware` is **open-loop** on PWM hardware: `read()` echoes the last command into `/joint_states`, so the control panel's blue dots follow the commands. Encoder feedback (bus read → `sensors/<board>` → `LucySystemHardware::read()`) is separate firmware and plugin work.

## 5. Checklist

- [ ] `module.toml` has a `name`, and `installer/gen_modules.py` was run
- [ ] `package.xml` and `CMakeLists.txt` install the right folders
- [ ] The entry xacro expands with and without `ros2_control_dir`
- [ ] `lucy.simulation@<robot>` starts, when the robot has a `gazebo/` folder
- [ ] Joint names match across URDF and `robot_definition.yaml`
- [ ] Only GLB meshes, with `LICENSE-ASSETS.md`
- [ ] `joint_preview` and `pixi run core` work with the new robot
- [ ] Control Center entry and `conflicts` updated
- [ ] Xacro smoke test passes (`pixi run test`)
- [ ] Reference files of the robot written with `LUCY_UPDATE_REFERENCES=1` by the tests of the `emulator`, `gazebo` and `hardware` backends, then read and committed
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
