# Emulated Hardware (MuJoCo)

The real hardware backend on emulated servos, to try it without a robot (Linux and macOS). The servos
answer on a fake USB port, with MuJoCo for the physics.

Only robots whose Feetech servos are on a USB adapter work, such as the SO-ARM101. Boards like the
RP2040 or the Arduino Mega are not emulated.

Start the arm in a first terminal, as you would plug it in:

```bash
pixi run -e full ros2 run lucy_emulated_hardware simulated-arm modules/robots/so_arm101_urdf
```

Then start Lucy in a second one, and pick the hardware backend:

```bash
LUCY_EMULATED_USB=$PWD/.lucy/emulated_usb pixi run -e full lucyd
```

With this variable, the hardware backend opens no real USB port. The panel names the arm
`SIMULATED-ARM` and offers to apply the calibration stored in its servos.

As real servos, they keep their torque when Lucy dies: the terminal of the arm tells which ones hold.
They ignore the speed, the acceleration and the torque limits they receive.
