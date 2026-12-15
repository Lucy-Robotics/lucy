# Lucy on an Android phone

Run Lucy on a phone, inside an Ubuntu container in Termux: on the emulator, or driving a real SO-101 plugged into the phone's USB port. Tested on a Pixel 7.

Android support is experimental and not a priority for now.

You need a 64-bit ARM phone, Android 12 or later, and about 8 GB of free storage.

## 1. Prepare the phone

1. Install Termux from its [GitHub releases](https://github.com/termux/termux-app/releases) (`arm64-v8a` APK). The Play Store version is outdated.
2. Stop Android from killing Lucy's processes:
   - Android 14+: Settings > System > Developer options > **Disable child process restrictions**.
   - Android 12 and 13, from a computer: `adb shell "settings put global settings_enable_monitor_phantom_procs false"`.

## 2. Install Ubuntu (in Termux)

```sh
pkg update && pkg install -y proot-distro
termux-wake-lock
proot-distro install ubuntu:24.04
proot-distro login ubuntu
```

`termux-wake-lock` keeps Lucy running when the screen is off.

## 3. Install Lucy (in Ubuntu)

```sh
apt update && apt install -y git curl python3
git clone https://github.com/Lucy-Robotics/lucy && cd lucy
python3 install.py --profile minimal
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && exec bash
```

The first install takes 10 to 30 minutes.

## 4. Run

```sh
lucy
```

Start **Core**, **Emulator** and **Control Panel**, then open http://localhost:4004 in the phone's browser.

Next time, open Termux and run `proot-distro login ubuntu`, then `lucy`.

## 5. Drive a real SO-101 (optional)

Android gives apps no `/dev/ttyACM0`: the arm's USB adapter is only reachable through [Termux:API](https://github.com/termux/termux-api). A small bridge in Termux opens it and exposes it to Lucy as a serial port.

You need a USB-C OTG adapter or cable, and the arm on its own power supply.

1. Install the Termux:API app from its [GitHub releases](https://github.com/termux/termux-api/releases) (the `+github` APK). It must come from the same place as Termux, otherwise Android refuses to pair them.
2. Install Lucy with the hardware backend (in Ubuntu):

   ```sh
   cd ~/lucy && python3 install.py --profile default
   ```

3. Build the bridge (in Termux, outside Ubuntu):

   ```sh
   pkg install -y termux-api libusb clang
   UBUNTU=$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs
   clang -O2 -o $PREFIX/bin/usb_serial_bridge $UBUNTU/root/lucy/modules/backends/hardware/android/usb_serial_bridge.c -lusb-1.0
   ```

4. Plug the arm in, then start the bridge (in Termux) and accept the USB permission prompt:

   ```sh
   termux-usb -l    # the adapter, e.g. ["/dev/bus/usb/002/003"]
   termux-usb -r -e "usb_serial_bridge $UBUNTU/tmp/lucy_serial 1000000" /dev/bus/usb/002/003
   ```

   Leave it running. It stops when the arm is unplugged: run it again after plugging it back.

5. In a second Termux session, `proot-distro login ubuntu`, then `lucy`, and start **Core**, **Hardware** and **Control Panel**.
