# Create an addon

An addon adds a feature to Lucy without changing its core. It works the same in an installed Lucy and in a clone, and needs no compiler.

| You want | Start with | Then look at |
|----------|------------|--------------|
| A button, a window or a page in the Control Panel | `lucy new addon my_button` | [random](../modules/addons/random), [poses](../modules/addons/poses) |
| A Python program that talks to ROS 2 | `lucy new program my_wave` | [device_camera](../modules/addons/device_camera) |
| A robot | `lucy new robot my_arm` | [Adding a robot](adding_robot_packages.md) |

## Your first addon

```bash
lucy new addon my_button
lucy dev
```

1. The first command writes `modules/addons/my_button/` in your Lucy folder and prints where it is. An update of Lucy never touches it.
2. The second one opens a Control Panel that shows each change you save. Its **CENTER** button moves every joint to the middle of its range, once you take control.
3. Open `panel/index.tsx` and change `caption: 'CENTER'`: the button changes at once. A mistake shows in the page, with its line.
4. Ctrl-C ends developer mode and builds your addon into the panel that `lucy` opens.

The first time, this downloads Node and the libraries of the panel, about 700 MB. A robot or a program does not need them.

## Your first program

`lucy new program my_wave` writes a Python program that makes a ghost of the robot wave in the 3D view. Its `module.toml` starts it with the robot. With `lucy dev`, saving a file restarts the simulated robot with your changes. A real robot is never restarted: start it again yourself.

What the program prints is in `.pixi/envs/default/share/lucy/.lucy/run/logs/my_wave.program@<robot>.log`.

## Share it

1. Put the folder of your module in a Git repository of its own, with `module.toml` at its root. The name of the repository becomes the name of the module: `my-wave` is `my_wave`.
2. Give its address. Anyone adds it to their Lucy, a robot too:

```bash
lucy add https://github.com/you/my-wave
```

`lucy update` updates the modules you added, and `lucy remove my_wave` removes one. A module is a program that can move the robot: add only those of people you trust.

## In a clone of Lucy

Everything above is the same, and a module can also hold ROS code: `lucy add` and `lucy install` build it. Its panel already shows each change you save, so `lucy dev` opens no second one.

Your modules are not part of Lucy: Git shows them as new files and `lucy update` leaves them alone. To propose one to Lucy, run `pixi run python installer/gen_modules.py`, which adds it to the catalog.

## Go further

- **Everything the panel gives you** is in [panelModules.ts](../control_panel/src/features/panelModules.ts): read the joints, send a pose, open a window, add a page.
- **Keep a link in place** while the user moves a joint, by returning a `jointConstraint`, like [tcp_lock](../modules/addons/tcp_lock).
- **A library** of npm goes in a `package.json` next to `index.tsx`, under `dependencies`. Lucy installs it. Use the React, antd and three of the panel, without listing them.
- **System packages** (only in a clone) go in `module.toml`, under `[pixi.dependencies]`, like [video_stream](../modules/addons/video_stream/module.toml). If your addon needs another one, add `requires = ["its_name"]`.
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
