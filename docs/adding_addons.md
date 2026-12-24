# Create an addon

An addon adds a feature to Lucy without changing its core. It is a folder in [modules/addons](../modules/addons) that holds a `module.toml`. Lucy finds it by itself.

| You want | You write | Example |
|----------|-----------|---------|
| A button, a window or a page in the Control Panel | `panel/index.tsx` | [random](../modules/addons/random), [poses](../modules/addons/poses) |
| A program that talks to ROS 2 | A ROS 2 package in `ros/` | [cli](../modules/addons/cli) |
| Both | `panel/` and `ros/` | [teleop_leader](../modules/addons/teleop_leader) |

## Your first addon

This one adds a button that moves every joint to the middle of its range.

1. Create `modules/addons/center/` with an empty `module.toml`, and a `README.md` whose first sentence says what the addon does.
2. Create `modules/addons/center/panel/index.tsx`:

   ```tsx
   /*
    * Copyright 2026 Lucy Robotics Team
    * SPDX-License-Identifier: GPL-3.0-or-later
    */

   import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';

   function useWindow({ isSending, joints, moveJointFraction }: ControlPage) {
       return {
           group: 'pose' as const,
           railItem: {
               key: 'center',
               icon: <span>C</span>,
               label: 'Center pose',
               caption: 'CENTER',
               onClick: () => joints.forEach(({ name }) => moveJointFraction(0.5, name)),
               disabled: !isSending,
           },
           window: null,
       };
   }

   const center: PanelModule = { useWindow };
   export default center;
   ```

3. Register it: `pixi run python installer/gen_modules.py`.
4. Install it: `lucy add center`.
5. Run `lucy`, start the emulator and turn **Control Robot** on. The **CENTER** button is in the Control Panel.

## Go further

- **Everything the panel gives you** is in [panelModules.ts](../control_panel/src/features/panelModules.ts): read the joints, send a pose, open a window, add a page.
- **System packages** go in `module.toml`, under `[pixi.dependencies]`, like [video_stream](../modules/addons/video_stream/module.toml). If your addon needs another one, add `requires = ["its_name"]`.
- **Start a program with a robot** by declaring a unit with `wanted_by = ["core.addons@%i"]` in `module.toml`, like [device_camera](../modules/addons/device_camera/module.toml). Use `tags = ["tools"]` instead when the user starts it by hand, like [navigation](../modules/addons/navigation/module.toml).
- **`./lucy --legacy`** reads `lucy_core_nodes` and `lucy_core_launches` resources instead, like [device_camera](../modules/addons/device_camera/ros/CMakeLists.txt).

## Move the robot safely

- Move joints with `publishPose` or `moveJointFraction`. They do nothing while **Control Robot** is off.
- Never publish joint commands from your own node. Send the pose to the panel, as `teleop_leader` does.
- Try it on the emulator before a real robot.

## Before you open a pull request

- Add a test in `panel/test/`, like [randomButton.test.ts](../modules/addons/random/panel/test/randomButton.test.ts).
- Run `yarn lint && yarn test` in `control_panel/`, and `pixi run test` if you have a ROS 2 package.
- Commit `installer/modules.json` and `pixi.toml` with your addon.
