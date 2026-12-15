# Lucy on an Android phone

Run Lucy on a phone, inside an Ubuntu container in Termux: on the emulator, or driving a real SO-101 plugged into the phone's USB port. Tested on a Pixel 7.

Android support is experimental and not a priority for now. Where it is heading: [ANDROID_ROADMAP.md](ANDROID_ROADMAP.md).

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

`termux-wake-lock` keeps Lucy running when the screen is off. The `lucy` command of section 5 takes it at each launch, and releases it with the USB bridge once Lucy's processes have stopped.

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

Next time, open Termux and run `proot-distro login ubuntu`, then `lucy`. After section 5, `lucy` in Termux does both.

## 5. Drive a real SO-101 (optional)

Android gives apps no `/dev/ttyACM0`: the arm's USB adapter is only reachable through [Termux:API](https://github.com/termux/termux-api). A small bridge in Termux opens it and exposes it to Lucy as a serial port.

You need a USB-C OTG adapter or cable, and the arm on its own power supply.

1. Install the Termux:API app from its [GitHub releases](https://github.com/termux/termux-api/releases) (the `+github` APK). It must come from the same place as Termux, otherwise Android refuses to pair them. If Play Protect says **App blocked to protect your device**, tap **More details**, then **Install anyway**.
2. Install Lucy with the hardware backend (in Ubuntu):

   ```sh
   cd ~/lucy && python3 install.py --profile default
   ```

3. Build the bridge and install the `lucy` command (in Termux, outside Ubuntu):

   ```sh
   pkg install -y termux-api libusb clang
   UBUNTU=$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs
   ANDROID_DIR=$UBUNTU/root/lucy/modules/backends/hardware/android
   clang -O2 -o $PREFIX/bin/usb_serial_bridge $ANDROID_DIR/usb_serial_bridge.c -lusb-1.0
   install -m755 $ANDROID_DIR/lucy_usb_bridge.sh $PREFIX/bin/lucy_usb_bridge
   install -m755 $ANDROID_DIR/lucy.sh $PREFIX/bin/lucy
   ```

4. Plug the arm in, then run `lucy` in Termux. It starts the bridge, which follows the arm when you unplug and plug it back, then opens Lucy in Ubuntu. Accept the USB permission prompt the first time, with **Always allow**.

5. Start **Core**, **Hardware** and **Control Panel**, then open http://localhost:4004 in the phone's browser and take control.

Next time: plug the arm in, open Termux and run `lucy`.
