# Android roadmap

Goal: a phone is the robot's brain. Anyone can plug an SO-101 into an Android phone, tap one icon, and control the arm, with as few permissions to unlock as possible.

## Where we are

[INSTALL_ANDROID.md](INSTALL_ANDROID.md) runs the full Lucy stack on a Pixel 7. It runs inside Ubuntu, under proot-distro, in Termux, and drives a real SO-101 over USB.

```
Termux (Android)                              Ubuntu (proot)
termux-usb ─► usb_serial_bridge ─► pty ─► /tmp/lucy_serial ─► lucy_host (Hardware module)
```

- `modules/backends/hardware/android/usb_serial_bridge.c` drives the USB adapter from the file descriptor `termux-usb` hands over, and exposes it as a pty.
- `lucy_host` opens that pty when it runs under Android (`ANDROID_ROOT` is set).
- `bringup/launch/android/` keeps lucy_api, ros2_control, `lucy_host` and their proot on the fast cores.

### What the user goes through today

1. Allow installs from unknown sources, then install Termux from GitHub.
2. Install Termux:API from GitHub, and get past Play Protect's "App blocked".
3. Turn off the phantom process killer (developer options or adb).
4. Install Ubuntu, then Lucy: several commands and about 8 GB.
5. Run `lucy` in Termux and accept the USB permission once: the bridge follows the arm across replugs.
6. Keep Termux on screen: see below.

### What we measured

- **Android gives the best cores to the app on screen.** With Termux on screen, the stack runs on all 8 cores and about 16% of the 10 ms control cycles overrun. With Chrome on screen (the panel), Termux drops to cores 0 to 5 and loses the two 2.85 GHz cores: about 80% overrun, plus freezes of 2 to 65 s. Each freeze cuts torque.
- **proot serves every system call from one thread.** Lucy pins it on the fast cores, which takes the mean cycle from 25 to 63 ms down to 11 ms.
- **Watching the panel on the same phone therefore slows the robot down.** Watching it from another device over Tailscale does not.

## The Lucy app

[apps/android](../apps/android/README.md) replaces everything the user goes through above: one app, installed from the Play Store, that runs the prebuilt Lucy in its own Ubuntu.

| The app | removes |
| --- | --- |
| Opens the SO-101 adapter (`1a86:55d3`) through Android's USB permission and runs the USB bridge itself | Termux:API and its Play Protect block, the USB prompt on every replug |
| Ships `proot`, Ubuntu and the prebuilt Lucy | Termux, the install commands and most of the 8 GB |
| Shows the panel in a WebView | the slowdown measured above: the app that runs the stack stays on screen |
| Runs a foreground service with a wake lock | Android stopping the stack when the screen turns off |

Termux stays the way to run modules the prebuilt package leaves out.

## Open questions

- How well does the app keep the 10 ms control cycle on a Pixel 7, screen on and off?
- Will Google accept the app for a public release? It is only built for the internal track so far.
- The app starts about 10 processes, and Android 12 kills those beyond 32 over all apps: does it hold next to other apps?
- Thermal throttling during long sessions: not measured yet.
- 2-byte Feetech reads (current, load, EEPROM) can still shift on a slow bus. The calibration wizard should not run on the phone until they are fixed.
