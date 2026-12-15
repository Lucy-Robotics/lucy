# robocar_urdf

Traxxas Slash 4x4 robocar: a Jetson Nano, a VESC driving the motor and the steering servo, and a Logitech F710 gamepad.

## Driving

On the hardware backend, `launch/vesc.launch.py` starts the VESC chain from the `vesc` driver module: `joy_teleop`, `ackermann_mux`, `ackermann_to_vesc` and `vesc_driver`.
Hold LB to drive by hand with the sticks.
Hold RB to let `/drive` through the mux, for the `teleop_gamepad` addon or any other node.
Releasing the button stops the car: the mux lock times out after 0.1 s and `ackermann_to_vesc` sends zero speed when commands stop.

## Jetson setup

- Lucy runs in an Ubuntu 24.04 distrobox, since the Jetson Nano stays on Ubuntu 18.04.
- Put `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` in `.env`: with Fast DDS on the Jetson, the C++ nodes never received the Python nodes' messages.
- The distrobox user needs the host `input` group id (104 on the robocar) to read the gamepad: `sudo usermod -aG 104 $USER` inside the box.
- Stop the robocar repository's `control` container before launching Lucy: both open `/dev/vesc`.
