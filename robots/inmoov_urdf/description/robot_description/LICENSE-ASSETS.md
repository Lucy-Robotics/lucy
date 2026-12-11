# Model assets license — CC BY-NC 4.0

The robot model assets in this package are **not** covered by the GPL-3.0
`LICENSE` at the package root. They are derived from the InMoov robot and are
licensed under the
[Creative Commons Attribution-NonCommercial 4.0 International](https://creativecommons.org/licenses/by-nc/4.0/)
license (CC BY-NC 4.0). **Commercial use is not permitted.**

Covered files:

- `meshes/` — all visual and collision meshes (compressed `.glb`, `full/` and
  `light/` levels of detail)

Everything else in the package (`description/**/*.xacro`, `launch/`,
`config/`, `scripts/`, `CMakeLists.txt`, `package.xml`) is GPL-3.0, see the
`LICENSE` at the package root.

## Attribution

- **Original design:** InMoov by Gaël Langevin — <https://inmoov.fr>.
  InMoov parts are published under a Creative Commons
  Attribution-NonCommercial license.

## Changes made

The meshes are not identical to the original InMoov parts: the per-link DAE
meshes were converted to compressed glTF binaries (`.glb`, meshopt
compression) at two levels of detail, `full/` and `light/` (simplified).
