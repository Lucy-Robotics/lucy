# robocar_urdf

Traxxas Slash 4x4 robocar: a Jetson Nano, a VESC driving the motor and the steering servo, an OAK-D Lite and a USB camera, driven with a DualSense or a Logitech F710.

## Driving

On the hardware backend, `launch/vesc.launch.py` starts the VESC chain from the `vesc` driver module: `ackermann_mux`, `ackermann_to_vesc` and `vesc_driver`.
Driving goes through the `teleop_gamepad` addon, from a gamepad on the computer that shows the control panel or on the car:

1. Turn Control Robot ON, then switch Drive on in the wheel drive card.
2. Open STREAM to see the OAK or the USB camera.
3. Hold L1 (LB) and drive as in Rocket League: R2 forward, L2 backward up to 0.8 m/s, left stick to steer, Circle (B) for full speed until R2 is released.
4. The Max speed slider in the wheel drive card sets the top speed, 4 m/s at start: lower it before the first run on the floor.

L1 also lets `/drive` through the mux for any other node, and nothing reaches the motor while it is released: the `teleop_gamepad` node publishes the mux lock `drive_enable`, so it follows the deadman when it is rebound in the panel's Gamepad page.
Autonomous driving from the `navigation` addon arrives on `/nav_drive` at a lower priority than `/drive`, so the gamepad overrides it, and it also only moves the car while L1 is held.
Releasing the button stops the car: the mux lock times out after 0.1 s and `ackermann_to_vesc` sends zero speed when commands stop.

## Jetson setup

- Lucy runs in an Ubuntu 24.04 distrobox, since the Jetson Nano stays on Ubuntu 18.04.
- Put `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` in `.env`: with Fast DDS on the Jetson, the C++ nodes never received the Python nodes' messages.
- Put `LD_PRELOAD=/usr/lib/aarch64-linux-gnu/libudev.so.1` in `.env` too: Pixi's libudev lists no USB device on the Jetson's 4.9 kernel, so the OAK is never found.
- The distrobox user needs the `video` group to read the USB camera: `sudo usermod -aG video $USER` inside the box.
- The distrobox user needs the host `input` group id (104 on the robocar) to read the gamepad: `sudo usermod -aG 104 $USER` inside the box.
- Stop the robocar repository's `control` container before launching Lucy: both open `/dev/vesc`.
- On the hardware backend, `launch/lidar.launch.py` publishes `/scan` from `/dev/lidar`: stop the robocar repository's `lidar` container first, since both open the same serial port.
