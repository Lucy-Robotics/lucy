# Lucy for Android

One app, without Termux: it runs the prebuilt Lucy on the phone, shows the Control Panel and drives an SO-101 plugged into the phone's USB port. It needs Android 12, a 64-bit ARM phone and 1 GB of free storage.

- With an arm plugged in, Lucy starts on it. Without one, it starts a simulated arm, and switches when you plug the arm in.
- The screen stays on. With an arm, Lucy keeps running and keeps control when the phone sleeps: use **Stop** in the notification. Without one, it stops about a minute after you leave the app.
- The panel answers on the phone only, on port 4004. Its settings can open it to a network: anyone on it can then take control.
- The app holds the modules of the [prebuilt package](../../docs/developer_lucy_packages.md): modules cannot be added on the phone.

## How it works

```
UsbManager ─► usb_serial_bridge ─► pty ─► /tmp/lucy_serial ─► lucy_host ─► ROS 2 ─► lucy_api ─► WebView
              (from the APK)              └──────────── Ubuntu, run by proot ───────────┘
```

- Android refuses to execute files an app writes, but lets it map them. `proot` and its loader ship in the APK and map the programs of the image.
- [image/build_image.sh](image/build_image.sh) packs Ubuntu, the package of Lucy and the files it runs as `lucy.image`, an asset the app unpacks again only when it changes. Calibrations live outside it and survive updates.
- `proot`, `talloc` and `libusb` are built from pinned sources by [CMakeLists.txt](app/src/main/cpp/CMakeLists.txt).

## Build

On a Linux arm64 machine, build the image, then copy it to `apps/android/app/src/main/assets/`:

```bash
pixi run prebuilt-package
apps/android/image/build_image.sh build/prebuilt/linux-aarch64 lucy.image
```

With the Android SDK and Java 21:

```bash
cd apps/android
./gradlew testDebugUnitTest lintDebug installDebug
```

Add `-PsimulationOnly` for an app without the real arm: no USB, no background service, fewer permissions.

## Publish

Run the **Android: publish the app** workflow: it builds the image and the signed bundle, and uploads them to the Play Store internal track. The Play Store gets the simulation only, until a video can show the background service with a real arm. It needs these repository secrets:

| Secret | Content |
| --- | --- |
| `ANDROID_KEYSTORE_BASE64` | The upload keystore, alias `upload` |
| `ANDROID_KEYSTORE_PASSWORD` | Its password |
| `PLAY_SERVICE_ACCOUNT_JSON` | A Google Cloud service account invited in the Play Console |
