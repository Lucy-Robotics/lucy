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
- `bringup/launch/android/` keeps rosbridge, ros2_control, `lucy_host` and their proot on the fast cores.

### What the user goes through today

1. Allow installs from unknown sources, then install Termux from GitHub.
2. Install Termux:API from GitHub, and get past Play Protect's "App blocked".
3. Turn off the phantom process killer (developer options or adb).
4. Install Ubuntu, then Lucy: several commands and about 8 GB.
5. Run `lucy` in Termux and accept the USB permission once: the bridge follows the arm across replugs.
6. Keep Termux on screen: see below.

### What we measured

- **Android gives the best cores to the app on screen.** With Termux on screen, the stack runs on all 8 cores and about 16% of the 10 ms control cycles overrun. With Chrome on screen (the panel), Termux drops to cores 0 to 5 and loses the two 2.85 GHz cores: about 80% overrun, plus freezes of 2 to 65 s. Each freeze cuts torque.
- **proot serves every system call from one thread.** Pinning it on the fast cores, now automatic, brought the mean cycle from 25 to 63 ms down to 11 ms.
- **Watching the panel on the same phone therefore slows the robot down.** Watching it from another device over Tailscale does not.

## The Lucy app

A small Android app, in Kotlin, that wraps what Termux does by hand. It changes no Lucy code: the stack still runs in Ubuntu, and the panel stays the same web page.

| The app | removes |
| --- | --- |
| Declares the SO-101 adapter (`1a86:55d3`) in its manifest and runs the USB bridge itself (the same C code, through JNI) | Termux:API and its Play Protect block, the bridge started by hand, the USB prompt on every replug ("always open with Lucy"), and it starts Lucy when the arm is plugged in |
| Shows the panel in a WebView | the slowdown measured above: the app that runs the stack stays on screen, so it keeps the fast cores |
| Runs a foreground service ("Lucy is running") | Android stopping the stack when the screen turns off |
| Installs Ubuntu and Lucy on first launch, with a progress bar | the install commands |

What is left to unlock: unknown sources (once), and the Termux settings below while the app still relies on Termux.

## Phases

1. **One command in Termux.** It needs no app, takes a few days, and is a prerequisite for phase 2.
   - Done: `lucy` in Termux starts the USB bridge, restarts it on replug, opens Ubuntu, then the launcher.
   - Done: one curl command installs Lucy from Termux (`installer/android/install.sh`), and `lucy` runs it, without entering Ubuntu.
   - Measure split screen (Termux and Chrome side by side). If Android keeps Termux on the fast cores there, the WebView matters less.
2. **The Lucy app on top of Termux.** About 1 to 2 weeks.
   - USB, WebView, foreground service and first-launch install, as above.
   - Termux:API is gone. The app starts the stack in Termux through its `RUN_COMMAND` intent, which needs `allow-external-apps` set once in Termux.
   - Distributed as an APK from GitHub releases.
3. **A standalone app, no Termux.** Several weeks; only if Android becomes a product target.
   - Android 10+ forbids running binaries the app downloads. The known workaround, used by UserLAnd and AnLinux, ships `proot` as a fake native library (`libproot.so`).
   - The app downloads the Ubuntu rootfs and the pixi environment (several GB) on first launch.
   - The Play Store will likely refuse it: GitHub releases or F-Droid instead.

## Open questions

- Does split screen keep Termux on the fast cores? (Phase 1 measurement.)
- Does the phantom process killer count the stack's processes against the app once the app starts them? Today the stack runs with it turned off.
- Thermal throttling during long sessions: not measured yet.
- 2-byte Feetech reads (current, load, EEPROM) can still shift on a slow bus. The calibration wizard should not run on the phone until they are fixed.
