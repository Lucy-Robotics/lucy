# robocar_urdf

Traxxas Slash 4x4 robocar: a Jetson Nano, a VESC driving the motor and the steering servo, an OAK-D Lite and a USB camera, driven with a DualSense or a Logitech F710.

## Driving

Driving goes through the `teleop_gamepad` addon, from a gamepad on the computer that shows the control panel or on the car, where the addon starts `game_controller_node`:

1. Turn Control Robot ON, then switch Drive on in the wheel drive card.
2. Hold L1 (LB) and drive as in Rocket League: R2 forward, L2 backward up to 0.8 m/s, left stick to steer, Circle (B) for full speed until R2 is released.
3. The Max speed slider in the wheel drive card sets the top speed, 4 m/s at start.

On the emulator backend, `scripts/robocar_emulator.py` stands in for the car: it follows `/drive` while the `teleop_gamepad` node holds the `drive_enable` lock open, and publishes `/odom` and the wheel and steering joints.
Releasing the deadman stops it: the lock times out after 0.1 s, and the speed drops to zero 0.2 s after the last command.

## Cameras

On every backend, `launch/webcam.launch.py` starts the USB camera when it is plugged. On the hardware backend, `control.launch.py` starts the OAK-D with `config/oak.yaml` when the `oak_camera` addon is installed (`lucy add oak_camera`). Both show in the panel's STREAM page.

- Put `LD_PRELOAD=/usr/lib/aarch64-linux-gnu/libudev.so.1` in `.env` on the Jetson: Pixi's libudev lists no USB device on its 4.9 kernel, so the OAK is never found.
- The user needs the `video` group to read the USB camera: `sudo usermod -aG video $USER`.

Start it with `ros2 launch lucy_bringup lucy.launch.py robot_package:=robocar_urdf`.
