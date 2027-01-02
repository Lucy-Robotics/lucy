# control_panel

Browser control panel for Lucy robots: React, TypeScript and Vite. It talks to the robot stack over rosbridge. Addons add their own pages from `modules/addons/*/panel`.

## Commands

CI runs these in `control_panel` with Node 26. Yarn is pinned to 4.18.0 through corepack:

```sh
npm install --global corepack
corepack yarn@4.18.0 install --immutable
corepack yarn@4.18.0 lint
corepack yarn@4.18.0 build
corepack yarn@4.18.0 coverage
LUCY_PANEL_MODULES=poses corepack yarn@4.18.0 quickbuild
corepack yarn@4.18.0 test
```

The `poses` build must not bundle mediapipe. CI also builds and tests with `modules/addons/*/panel` removed, so core code must not import from an addon.

## Layout

- `src/Pages`, `src/Components`, `src/features`: route views and UI
- `src/Services/ros`: rosbridge connection (`ros.service.ts`) and one handler per concern in `handlers`
- `src/Services/meshes`: mesh loading
- `src/Constants`: ROS names (`rosConfig.ts`), hardware config keys (`hardwareConfig*.ts`), routes, themes
- `src/hooks`, `src/contexts`, `src/Utils`: shared logic
- `test`: `*.test.ts` and `run-*-tests.ts`, run by the Node test runner, with `fakeRosBridge.ts` and `stubs`
- `docs`: panel documentation
- `vite.config.ts`: picks panel modules from `LUCY_PANEL_MODULES`

## Always

- Never move, torque-enable or take control of a real robot. Test against `test/fakeRosBridge.ts` or a simulated stack.
- Topic, service and action names, message types and hardware YAML keys are shared with `modules/core`, `modules/backends` and `modules/robots`. Run `git grep` for the name across the whole repo before changing one.
- The panel knows no robot, addon or backend: in `src`, never write the name of one, nor a case for one. A module describes itself (`module.toml`, `<lucy_capabilities>` in its URDF, `PanelModule` in its `panel/index.tsx`): read that, and add a field there when it lacks one. `test/knowsNoModule.test.ts` checks the names.
- The audio topics `/mic_audio` and `/audio` are set in `src/Constants/rosConfig.ts`.
- Panel code in `modules/addons/*/panel` is built and tested with this package. Check it when you change shared types.
- `yarn.lock` changes only with `package.json`. Do not edit it by hand.
- UI changes come with before and after screenshots.
