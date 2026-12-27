# POC hardware with 3d view

## Firmware
1. Linux Serial Port Access (one-time setup)
pixi run setup-udev

Linux realtime control loop (optional, one-time setup, then log out and back in)
pixi run setup-realtime
Undo: sudo rm /etc/security/limits.d/99-lucy-realtime.conf, then log out and back in

2. Build firmware (colcon package, also builds the host mcu_bridge; `pixi run build` builds every firmware of the installed modules)
pixi run firmware-build-rp2040

3. Flash rp2040 (colcon installs the UF2 image)
sudo picotool load -fx install/lucy_rp2040/share/lucy_rp2040/firmware/rp2040.uf2

## Run

1. Start the robot with lucyd (calibration and the `require_calibrated` gate are lucyd units). The robot
   package names its bridge with `bridge:` in `config/control.launch.yaml`: `host` drives USB-serial servos
   from the host (SO-ARM101), `mcu_bridge` relays to the microcontroller boards. The bridges are units of
   the robot module. `inmoov_urdf` declares its own `inmoov_urdf.robot@<instance>`. `inmoov_i2_urdf` declares no units yet: use `hardware.robot@<instance> --arg inmoov_i2_urdf`.
pixi run lucyctl -- start so_arm101_urdf.robot@so1 --arg so_arm101_urdf

2. Run control panel
pixi run panel-dev

3. Run the host firmware by hand (only when debugging it outside the stack)
ros2 run lucy_host host-firmware so_arm
