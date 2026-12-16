# robocar_urdf

Traxxas Slash 4x4 robocar: a Jetson Nano, a VESC driving the motor and the steering servo, and a Logitech F710 gamepad.

## Driving

On the hardware backend, `launch/vesc.launch.py` starts the VESC chain from the `vesc` driver module: `ackermann_mux`, `ackermann_to_vesc` and `vesc_driver`.
Driving goes through the `teleop_gamepad` addon: turn Control Robot ON in the control panel, switch the gamepad on in the wheel drive card, then hold RB and use the sticks.
RB also lets `/drive` through the mux for any other node, and nothing reaches the motor while it is released: the `teleop_gamepad` node publishes the mux lock `drive_enable`, so it follows the deadman when it is rebound in the panel's Gamepad page.
Autonomous driving from the `navigation` addon arrives on `/nav_drive` at a lower priority than `/drive`, so the gamepad overrides it, and it also only moves the car while RB is held.
Releasing the button stops the car: the mux lock times out after 0.1 s and `ackermann_to_vesc` sends zero speed when commands stop.

## Jetson setup

- Lucy runs in an Ubuntu 24.04 distrobox, since the Jetson Nano stays on Ubuntu 18.04.
- Put `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` in `.env`: with Fast DDS on the Jetson, the C++ nodes never received the Python nodes' messages.
- The distrobox user needs the host `input` group id (104 on the robocar) to read the gamepad: `sudo usermod -aG 104 $USER` inside the box.
- Stop the robocar repository's `control` container before launching Lucy: both open `/dev/vesc`.
- On the hardware backend, `launch/lidar.launch.py` publishes `/scan` from `/dev/lidar`: stop the robocar repository's `lidar` container first, since both open the same serial port.
