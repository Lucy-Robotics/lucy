# apps/windows

`Lucy.exe`, the Windows installer and launcher for Lucy: C#, .NET 8 and WPF. It installs Lucy already built (`Core/PrebuiltLucy.cs`), or clones this repo and runs `install.py`, then drives the stack through lucyd. Windows runs the emulator and hardware backends, not Gazebo.

## Commands

CI runs these on Windows in `apps/windows` with the .NET 8 SDK:

```sh
dotnet test Lucy_windows.Tests/Lucy_windows.Tests.csproj --configuration Release
dotnet publish Lucy_windows.csproj --configuration Release --output publish
```

After publish, CI checks that the product version of `publish/Lucy.exe` starts with the content of `version.txt` at the repo root, without a leading `v`.

The installer end-to-end test runs in `.github/workflows/e2e.yml`, job `windows-installer`, which compiles Lucy, and in `prebuilt.yml`, job `windows`, which installs its packages (`LUCY_RELEASE`). It runs the tests filtered on `InstallerEndToEnd` and installs Lucy from scratch into `D:\Lucy`, set by `LUCY_INSTALL_E2E`. Without that variable the test returns at once.

## Layout

- `Core`: processes, environment, Git, tool detection and installation
- `Lucyd`: lucyd process, protocol client, state of its units, unit logs
- `Launcher`: rows, robot switching, ROS tools, update and rebuild tasks
- `Views`, `Controls`, `Theme`, `Mvvm`, `assets`: windows, view models and UI building blocks
- `Lucy_windows.Tests`: xUnit tests, with `InstallerEndToEnd`
- `Lucy_windows.sln`, `Lucy_windows.csproj`: solution and app project

## Always

- Never move, torque-enable or take control of a real robot. `LUCY_E2E` and `LUCY_INSTALL_E2E` start the stack. Set them only on a machine with no robot connected.
- `version.txt` at the repo root must match the exe version. The csproj reads it, so do not set another version in the project.
- `installer` and `launcher` own `install.py`, the `.env` file and `launcher/config/`. `apps/lucyd` owns the protocol and `.lucy/`. Check them before changing how Lucy.exe reads or writes them.
- The installer clones the repo by branch name from `git ls-remote --heads`. Do not rely on tags.
- CI for this app runs when `apps/windows/**` or `version.txt` change.
