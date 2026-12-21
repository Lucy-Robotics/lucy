# Lucy on an Android phone

Run Lucy on a phone, inside an Ubuntu container in Termux: on the emulator, or driving a real SO-101 plugged into the phone's USB port. Tested on a Pixel 7.

Android support is experimental. The [Lucy app](../apps/android/README.md) does all of this without Termux and is in internal testing. Where it is heading: [ANDROID_ROADMAP.md](ANDROID_ROADMAP.md).

You need a 64-bit ARM phone, Android 12 or later, and about 8 GB of free storage.

## 1. Prepare the phone

1. Install Termux from its [GitHub releases](https://github.com/termux/termux-app/releases) (`arm64-v8a` APK). The Play Store version is outdated.
2. Stop Android from killing Lucy's processes:
   - Android 14+: Settings > System > Developer options > **Disable child process restrictions**.
   - Android 12 and 13, from a computer: `adb shell "settings put global settings_enable_monitor_phantom_procs false"`.

## 2. Install Lucy (in Termux)

```sh
curl -fsSL lucy-robotics.com/android | sh
```

[`installer/android/install.sh`](../installer/android/install.sh) installs an Ubuntu container in Termux, Lucy inside it, and the `lucy` command in Termux. It asks whether you drive a real SO-101: answer `y` to also install the hardware backend and the USB bridge of section 4. It takes 10 to 30 minutes and keeps the phone awake meanwhile.

## 3. Run

```sh
lucy
```

Start **Core**, **Emulator** and **Control Panel**, then open http://localhost:4004 in the phone's browser.

`lucy` keeps the phone awake while Lucy runs, and lets it sleep again once you exit the workspace.

## 4. Drive a real SO-101 (optional)

Android gives apps no `/dev/ttyACM0`: the arm's USB adapter is only reachable through [Termux:API](https://github.com/termux/termux-api). A small bridge in Termux opens it and exposes it to Lucy as a serial port.

You need a USB-C OTG adapter or cable, and the arm on its own power supply.

1. Install the Termux:API app from its [GitHub releases](https://github.com/termux/termux-api/releases) (the `+github` APK). It must come from the same place as Termux, otherwise Android refuses to pair them. If Play Protect says **App blocked to protect your device**, tap **More details**, then **Install anyway**.
2. If you answered `n` during the install, add the hardware backend and the USB bridge:

   ```sh
   curl -fsSL lucy-robotics.com/android | sh -s -- --hardware
   ```

3. Plug the arm in, then run `lucy`. The USB bridge follows the arm when you unplug and plug it back. Accept the USB permission prompt the first time, with **Always allow**.

4. Start **Core**, **Hardware** and **Control Panel**, then open http://localhost:4004 in the phone's browser and take control.

Next time: plug the arm in, open Termux and run `lucy`.
