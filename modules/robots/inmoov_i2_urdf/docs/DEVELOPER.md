# Developer guide: `inmoov_i2_urdf`

ROS 2 **Jazzy**. For contributors who change URDF/xacro, meshes, RViz config, hardware YAML, or launch files. Bringup, the hardware plugin and the config pipeline live in [`modules/core/`](../../../core/README.md) (developer notes: [`docs/core/DEVELOPER.md`](../../../../docs/core/DEVELOPER.md)).

---

## 1. Role of this package

| Concern | Lives in |
|---------|----------|
| Robot description (xacro, meshes, materials, joint limits, collisions) | `description/` |
| ros2_control hardware interfaces (hardware, Gazebo, emulator) | generated in `~/.cache/lucy/robots/inmoov_i2_urdf/generated/` |
| Gazebo (gz-sim) physics tuning | `description/gazebo/inmoov_gazebo_physics.xacro` (plugin, sensors and bridge map are generated in `~/.cache/lucy`) |
| Robot definition (boards, actuators, sensors, stock limits) | `config/robot_definition.yaml`; active preset `~/.local/share/lucy/robots/inmoov_i2_urdf/hardware/active.yaml`, see [hardware_mapping.md](hardware_mapping.md) |
| Controller parameters | generated in `~/.cache/lucy/robots/inmoov_i2_urdf/generated/controllers.yaml` |
| RViz saved layout | `config/inmoov_rviz.rviz` |
| Launches (RViz, gz-sim, control, preview) | `launch/` |

For the i2 boards and wiring, see [inmoov_i2.md](inmoov_i2.md).

---

## 2. Layout

```text
inmoov_i2_urdf/
├── package.xml / CMakeLists.txt
├── docs/                         # this file, hardware_mapping.md, inmoov_i2.md
├── launch/                       # 5 entry points (see §4)
├── config/                       # robot_definition.yaml, control.launch.yaml, RViz config
├── description/
│   ├── urdf/inmoov.urdf.xacro    # top-level entry
│   ├── robot_description/
│   │   ├── urdf/properties.xacro          # model_scale (single source of truth)
│   │   ├── urdf/robot_description.urdf.xacro
│   │   └── meshes/{full,light}/           # 317 compressed GLBs per level (<part>.obj.glb, <part>.stl.glb)
│   └── gazebo/                   # sim-only physics overrides
├── worlds/default.sdf            # used by gazebo.launch.py
└── test/                         # pytest suite (run via colcon test)
```

---

## 3. Build and install

`CMakeLists.txt` installs `launch/`, `config/`, `description/`, `docs/`, `worlds/` to `share/inmoov_i2_urdf/`. Launches resolve paths from `get_package_share_directory("inmoov_i2_urdf")`.

```bash
pixi run build      # from the repository root; or, in `pixi run shell`:
colcon build --symlink-install --packages-select inmoov_i2_urdf lucy_ros2_control_hardware
```

`--symlink-install` makes edits to `description/`, `launch/` and `config/` effective on the next `ros2 launch`: rebuild only after changes to `CMakeLists.txt`, `package.xml`, `test/`, or files outside the installed directories.

No `package.xml` dependency on `lucy_ros2_control_hardware` (would cycle: `lucy_ros2_control_hardware` depends on this URDF). Both are built from the same repository; combo launches still need `lucy_ros2_control_hardware` at runtime.

---

## 4. Launch files

| Launch | What it starts | Typical use |
|--------|----------------|-------------|
| `control.launch.py` | `lucy_control_supervisor` → `robot_state_publisher` + `ros2_control_node` + controller spawners. Hardware backend (or the emulator with `use_mock_hardware:=true`). | Bench / Lucy bringup without the panel. |
| `gazebo.launch.py` | `gz sim`, `/clock` + camera bridges, `create` to spawn the robot, `gz_ros2_control` plugin path, controller spawners. | Standalone Gazebo session. |
| `joint_preview.launch.py` | `robot_state_publisher` + `joint_state_publisher_gui` + RViz. | Sweep URDF `<limit>` values with sliders, validate collisions visually. |
| `rviz.launch.py` | RViz2 only. Forwarded by `lucy_bringup` when `rviz:=true`. | Already covered by full bringup. |
| `rviz_standalone.launch.py` | RViz2 only. | Second-terminal view when another stack publishes `/robot_description` + `/joint_states`. |

Common arguments are listed in the root [README.md](../README.md#quick-launches).

---

## 5. Xacro architecture

`description/urdf/inmoov.urdf.xacro` is the **only entry point**. Top-level arguments and includes:

```xml
<xacro:arg name="base_path"        default="."/>
<xacro:arg name="use_gazebo_sim"   default="false"/>
<xacro:arg name="use_mock_hardware" default="false"/>
<xacro:arg name="controller_config" default=""/>
<!-- Empty: bare description (joint preview, tests). Launches pass ~/.cache/lucy/.../generated. -->
<xacro:arg name="ros2_control_dir" default=""/>
<xacro:arg name="ros2_control_file" default="inmoov_ros2_control.xacro"/>

<xacro:include filename="../robot_description/urdf/properties.xacro"/>
<xacro:include filename="../robot_description/urdf/robot_description.urdf.xacro"/>

<!-- hardware and emulator only; Gazebo provides its own gz_ros2_control via gazebo.xacro -->
<xacro:if value="${ros2_control_dir != '' and not use_gazebo_sim}">
  <xacro:include filename="$(arg ros2_control_dir)/$(arg ros2_control_file)"/>
</xacro:if>

<xacro:if value="$(arg use_gazebo_sim)">
  <xacro:include filename="../gazebo/inmoov_gazebo_physics.xacro"/>
</xacro:if>
<xacro:if value="${ros2_control_dir != '' and use_gazebo_sim}">
  <xacro:include filename="$(arg ros2_control_dir)/gazebo.xacro"/>
</xacro:if>
```

| File | Responsibility |
|------|---------------|
| `robot_description/urdf/properties.xacro` | `model_scale` xacro property, the **single** length-scale knob. Multiplies every joint/visual/collision `<origin xyz>` and primitive size in the body URDF. |
| `robot_description/urdf/robot_description.urdf.xacro` | Links, joints, visuals (`<mesh>`), collisions (`<mesh>` or primitive), inertias, named `<material>` definitions, and `<material name="…"/>` refs on visuals. |
| `robot_description/meshes/{full,light}/*.glb` | Compressed GLBs converted from the i2 OBJ (visual) and STL (collision) meshes. The xacro still names `meshes/<part>.obj` / `.stl`; only the control panel loads the GLBs (RViz and Gazebo download the originals, see `config/sim_meshes.yaml`). |
| `<cache>/inmoov_ros2_control.xacro` | `<ros2_control>` block: selects `gz_ros2_control/GazeboSimSystem` (Gazebo) or `lucy_ros2_control_hardware/LucySystemHardware` (hardware and emulator, `publish_actuators:=false` turns the micro-ROS publisher off on the emulator). Each `<command_interface name="position">` carries `<param name="min/max">` from the URDF `<limit>`; `LucySystemHardware` clamps to that envelope. The stock `gz_ros2_control` plugin in this workspace does **not** apply the clamp. |
| `<cache>/gazebo.xacro` | gz-sim only, **generated by `lucy_config_generator`**. Declares the `gz_ros2_control` system plugin (so `controller_manager` runs inside Gazebo) plus the simulated camera sensors. Replaces the old hand-written `inmoov_gz_ros2_control.xacro`. |
| `<cache>/gazebo_bridge.yaml` | gz-sim only, **generated** `ros_gz_bridge` config mapping gz topics to ROS topics (clock, camera images, sensor arrays). `gazebo.launch.py` republishes the raw camera topics into the compressed topics declared under `cameras:` in `active.yaml`. |
| `gazebo/inmoov_gazebo_physics.xacro` | gz-sim only, `<static>` on the stand, body/hand friction (`mu1/mu2`), contact stiffness (`kp/kd`), `self_collide` flags. **No colours** (see §6). |

`<cache>` is `~/.cache/lucy/robots/inmoov_i2_urdf/generated/`. Launches regenerate it from `active.yaml` when needed (`ensure_generated`), so deleting it is always safe. Editing joint names or interfaces means editing the URDF and `config/robot_definition.yaml` together; the hardware → ros2_control generation lives in `lucy_config_generator`.

---

## 6. Editing the URDF

### 6.1 `model_scale`

Single number in `description/robot_description/urdf/properties.xacro`. Current `0.10604` gives the measured crown height of 1.81 m. Every joint/visual/collision position, primitive size and `<mesh scale>` in the body URDF is multiplied by it; **never** scale individual visuals; change this value instead. Inertials are in SI for this scale and must be re-estimated when it changes.

### 6.2 Adding / removing a link or joint

1. Edit `robot_description.urdf.xacro`. Wrap every new joint/visual/collision `<origin xyz="…">` and primitive size in `${model_scale * N}`. Leave `<inertial>` origins in SI.
2. If the visual has a mesh, also write a paired `<collision>` (same origin + mesh).
3. Pick or define a `<material name="Material.NNN">` and reference it on the new `<visual>` so RViz / LCP get a colour.
4. Add the actuator to `config/robot_definition.yaml` if the new joint is actuated. The next launch reseeds `active.yaml` (the old one goes to `backups/`) and regenerates the cache.
5. Validate: `colcon test --packages-select inmoov_i2_urdf` (xacro smoke + collisions present + joint limits) and `joint_preview.launch.py`.

### 6.3 Replacing a mesh

The repository holds only the GLBs, not the original OBJ/STL meshes. Convert the new mesh where the originals live (`pixi run robot-glb <robot>` with [`tools/mesh_tools`](../../../../tools/mesh_tools/README.md) needs them next to the xacro), then commit only `meshes/full/<part>.<ext>.glb` and `meshes/light/<part>.<ext>.glb`. Keep the `<mesh filename="${mesh_dir}/<part>.<ext>"/>` name and its `${model_scale}` scale in the xacro.

### 6.4 Materials

| Viewer | Colour source |
|--------|---------------|
| **RViz** | URDF `<material name="X"><color rgba="…"/></material>` referenced on the visual (single colour per visual). |
| **Control panel** (Three.js, TEXTURE on) | Materials embedded in each GLB, per submesh (carried over from the original OBJ/MTL). |

Changing only the URDF `<material>` changes RViz, not the control panel. To change the panel colour, fix the original mesh material and convert it again (§6.3).

### 6.5 Joint limits

Limits are per-joint, in radians, on the `<limit lower="…" upper="…"/>` of each actuated joint in `robot_description.urdf.xacro`. They are **decoupled** from the hardware mapping (`active.yaml`): the hardware mapping handles servo↔URDF conversion (`offset_deg`, `direction`, `scale`: see [hardware_mapping.md](hardware_mapping.md)).

`lucy_config_generator` copies the `<limit lower upper>` of every actuated joint into the `<command_interface name="position">` block of the regenerated `inmoov_ros2_control.xacro` as `<param name="min/max"/>` (radians). At runtime, `LucySystemHardware` clamps `hw_commands_` to that envelope before the actuator mapping. Stock `gz_ros2_control` does **not** apply this clamp; rely on URDF `<limit>` enforcement coming from the spawned model when running in Gazebo.

See §7.

---

## 7. Calibration workflow

Two independent concerns: **collisions** (rarely revisited once correct) and **joint limits** (per joint, by hand).

### 7.1 Collisions

Strategy is **all-mesh, per-visual**: every `<visual><mesh/>` in every link gets a paired `<collision>` reusing the same origin + mesh. Multi-mesh body links (`torso_y_link` with ~80 sub-DAEs) collide as the full visual hull. Hand-authored primitives on root frames (`base_node`, `stand_link`) are preserved.

Workflow:

1. **Manual edit**: hand-author `<collision>` blocks in `robot_description.urdf.xacro`, mirroring the matching `<visual>` origin + mesh filename, or use a primitive (`<box>`, `<cylinder>`, `<sphere>`) when a mesh is overkill. Wrap dimensions in `${model_scale * N}`.
2. **Visual check**:
   ```bash
   ros2 launch inmoov_i2_urdf joint_preview.launch.py
   ```
   The default RViz config has two `RobotModel` displays, opaque visual + translucent collision overlay. Toggle the visual off to see only collisions (what PyBullet / Gazebo will see); raise alpha for clarity. Drive joints with the sliders and look for:
   - collisions that don't hug the mesh (DAE artefact),
   - non-adjacent links interpenetrating at neutral pose,
   - missing collisions on links you care about.

### 7.2 Joint limits: by hand (preferred for actuator end-stops)

1. Power off the motors, back-drive the real joint to each mechanical extreme.
2. Read off the URDF angle (mind the joint-axis sign).
3. Edit the matching `<limit lower="…" upper="…"/>` in `robot_description.urdf.xacro`. Add a trailing `<!-- = X deg .. Y deg -->` comment for readability.
4. Reload:
   ```bash
   # Quick slider preview
   ros2 launch inmoov_i2_urdf joint_preview.launch.py
   # OR in a running stack, without relaunching
   ros2 service call /lucy_control/restart std_srvs/srv/Trigger {}
   ```

### 7.3 Integrated check (Gazebo + RViz)

After calibration, validate in the full stack:

```bash
# Emulator backend (LucySystemHardware with publish_actuators:=false; no Gazebo, no real motors)
ros2 launch lucy_bringup lucy.launch.py robot_package:=inmoov_i2_urdf rviz:=true

# Headless Gazebo (server-only with EGL rendering: camera sensors keep producing frames)
ros2 launch lucy_bringup lucy.launch.py robot_package:=inmoov_i2_urdf backend:=gazebo headless:=true

# Gazebo with GUI + RViz (X11 required)
ros2 launch lucy_bringup lucy.launch.py robot_package:=inmoov_i2_urdf backend:=gazebo rviz:=true
```

Hot-reload after editing the URDF:

```bash
ros2 service call /lucy_control/restart std_srvs/srv/Trigger {}
```

This restarts `robot_state_publisher` + `ros2_control` with the new URDF. **Caveat**: when the ros2_control topology changes (joints added/removed, hardware system swapped), Gazebo must be **relaunched**: `gz_ros2_control` loads once at world spawn and does not re-read.

---

## 8. Hardware mapping (pointer)

`config/robot_definition.yaml` describes the robot: boards, actuators, sensors, pins, servo types and stock physical limits. On first launch it seeds `~/.local/share/lucy/robots/inmoov_i2_urdf/hardware/active.yaml`, the **single source of truth** for this robot, where the control panel writes the physical limits (`offset`, `limit_min`, `limit_max`, `default`). The schema, semantics, and validation rules live in [hardware_mapping.md](hardware_mapping.md).

Named presets under `hardware/configs/` are snapshots. The `meta:` block of `active.yaml` records which preset is active and whether it was flashed.

For the i2 boards and wiring, see [inmoov_i2.md](inmoov_i2.md).

---

## 9. Tests

```bash
pixi run shell     # from the repository root
colcon build --symlink-install --packages-select inmoov_i2_urdf lucy_ros2_control_hardware \
  --cmake-args -DBUILD_TESTING=ON
colcon test --packages-select inmoov_i2_urdf --event-handlers console_direct+
colcon test-result --verbose
```

| Test | What it checks |
|------|----------------|
| `test_xacro_smoke.py` | `inmoov.urdf.xacro` expands cleanly with default args and with `use_gazebo_sim:=true`. |
| `test_joint_limits.py` | Every actuated joint has a `<limit>` and limits are within plausible ranges. |
| `test_collisions_present.py` | Every `<visual><mesh/>` has a matching `<collision>`. |
| `test_model_scale.py` | Every mesh scale and non-inertial `<origin xyz>` uses `${model_scale}`. |
| `test_hardware_yaml.py` | `robot_definition.yaml` schema, board references, virtual-pin contiguity, etc. |

The repository CI (`.github/workflows/ci.yml`) runs these tests when `modules/robots/` changes.

---

## 10. RViz

- Layout: `config/inmoov_rviz.rviz`: opaque `RobotModel (Visual)` + translucent `RobotModel (Collision)` overlay. Pin RViz version expectations in release notes if the file breaks across upgrades.
- TF chain: `joint_state_broadcaster` → `/joint_states` → `robot_state_publisher` → TF → `RobotModel`.

---

## 11. Extension checklist

1. **New link / joint / mesh**: update the xacro, add the paired `<collision>`, run the test suite. Pick or define a `<material>` (RViz colour).
2. **New ros2_control joint**: add it to the URDF and `config/robot_definition.yaml`; the ros2_control xacro, controllers and firmware config are generated.
3. **New launch argument**: propagate to `lucy_bringup` if integrators set it; document in this file and the root README.
4. **New mesh**: verify it has triangle geometry (no `<lines>`-only) and a reasonable material.
5. **Licensing**: InMoov-derived assets keep their CC BY-NC 4.0 attribution; add new sources to [`LICENSE-ASSETS.md`](../description/robot_description/LICENSE-ASSETS.md).

---

## 12. Contributing

The package's `CONTRIBUTING.md` carries the GPL-3.0 "contributing" wording expected by `ament_copyright`. Repository rules: [`.github/CONTRIBUTING.md`](../../../../.github/CONTRIBUTING.md) and the [Code of Conduct](../../../../.github/CODE_OF_CONDUCT.md).

- Match ROS 2 / ament style; run `colcon test --packages-select inmoov_i2_urdf` before submitting.
- Update this guide or the package `README.md` whenever the layout or workflow changes.
