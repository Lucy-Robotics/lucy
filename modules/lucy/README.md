# lucy

Whole-robot targets: a robot on one backend plus the control panel, in one go.

Each target runs in an instance named after the robot.

| Target | Starts |
|---|---|
| `lucy.emulator@` | `emulator.robot@`: ros2_control on the emulator, joints echo the command |
| `lucy.simulation@` | `gazebo.robot@`: the robot in Gazebo, in the world given as second argument |
| `lucy.mujoco@` | `mujoco.robot@`: the robot in MuJoCo |
| `lucy.emulated_hardware@` | `emulated_hardware.robot@`: the hardware backend on emulated servos |
| `lucy.hardware@` | `hardware.robot@` and the robot's bridges (`<robot>.robot@`, when the robot module has one) |

All of them also want `control_panel.dev` (http://localhost:4004), shared by every instance.

They carry the tag `robot`, declared exclusive: lucyd runs at most one of them per robot
instance (stop the emulator before starting the hardware), and `lucy-tui` lists them in its
Backend section.

Start one from `lucy-tui` (Launch tab), or with lucyctl:

```sh
lucyctl start lucy.emulator@so_arm101_urdf
lucyctl start lucy.simulation@so_arm101_urdf:cube    # a world of modules/backends/gazebo/worlds
```

Name the instance yourself with `lucyctl start lucy.emulator@left --arg so_arm101_urdf`.

`lucy.change@random+-poses` adds `random` and removes `poses` in one run, as `lucy add` and `lucy remove` do: it is
inactive once done, and failed when the command failed. The Update button of the control panel's Manage windows starts
it and shows its steps. lucyd only accepts ids of `installer/modules.json` in it. It ends with a `reload`.

A target whose backend is not installed is unavailable: `lucyd check` skips it, `start`
refuses it, and `lucy-tui` hides it.
