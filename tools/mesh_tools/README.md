# mesh_tools

Converts robot meshes (DAE, STL, OBJ) into the compressed GLBs the [control panel](../../control_panel/) loads.

Each mesh gets `full/<mesh>.glb` and `light/<mesh>.glb` in folders beside it.

## Use

From the repo root:

```bash
pixi run robot-glb <robot>     # <robot> is a folder of modules/robots/, e.g. so_arm101_urdf
```

or by hand, in `tools/mesh_tools/`:

```bash
npm ci
node src/cli.ts <path to a robot folder>
npm test
```

## Limitation

The repo keeps only the GLBs: the original DAE, STL and OBJ meshes are not committed under `modules/robots/`. So `robot-glb` cannot regenerate a robot's GLBs from this repo. Convert where the original meshes live, then commit only the resulting `full/` and `light/` GLBs.
