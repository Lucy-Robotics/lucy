# Model assets license: Apache-2.0

The robot model assets in this package are **not** covered by the GPL-3.0
`LICENSE` at the package root. They come from the SO-ARM100 project by
TheRobotStudio and are licensed under the
[Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)
(the license of <https://github.com/TheRobotStudio/SO-ARM100>, checked
2026-12-11 at commit 141aea7).

Covered files:

- `meshes/`: all visual and collision meshes (compressed `.glb`, `full/` and
  `light/` levels of detail)
- the link geometry, joint origins and inertial values in
  `urdf/robot_description.urdf.xacro`, which come from the upstream
  `so101_new_calib.urdf`

The cube to grab, `../objects/hollow_cube.stl`, is not theirs: the Lucy Robotics
team made it, under the repository license.

Everything else in the package (`launch/`, `config/`, `scripts/`,
`CMakeLists.txt`, `package.xml` and the xacro structure) is GPL-3.0, see the
`LICENSE` at the package root.

## Attribution

- **Original design:** Standard Open SO-100 & SO-101 Arms, by TheRobotStudio
  (Rob Knight) with Hugging Face (Pepijn Kooijmans, Remi Cadene, Simon
  Alibert and others): <https://github.com/TheRobotStudio/SO-ARM100>.
- **Source files:** `Simulation/SO101/so101_new_calib.urdf` and its STL
  meshes, generated with onshape-to-robot.

## Changes made

- the URDF was converted to xacro and wired to the Lucy ros2_control setup;
- the STL meshes were converted to compressed glTF binaries (`.glb`, meshopt
  compression) at two levels of detail, `full/` and `light/` (simplified).
