# Emulated Hardware (MuJoCo)

The real hardware backend on emulated servos, to try it without a robot (Linux and macOS). The servos
answer on a fake USB port, with MuJoCo for the physics.

Only robots whose Feetech servos are on a USB adapter work, such as the SO-ARM101. Boards like the
RP2040 or the Arduino Mega are not emulated.

Install it with `lucy add emulated_hardware`, which brings `hardware` and `mujoco`, then pick
**Emulated Hardware (MuJoCo)** among the backends. The panel names the arm `SIMULATED-ARM` and offers to apply
the calibration stored in its servos.

This backend opens no real USB port, and keeps its calibration apart from the ones of your robots.

As real servos, they keep their torque when Lucy dies. To see it, run the arm outside Lucy:

```bash
export LUCY_EMULATED_USB=$PWD/.lucy/emulated_usb
pixi run -e full ros2 run lucy_emulated_hardware simulated-arm modules/robots/so_arm101_urdf .lucy/headless
```

Start Lucy in a second terminal with the same variable, and pick the **Hardware** backend: the first terminal
tells which servos hold.

The servos ignore the speed, the acceleration and the torque limits they receive.
