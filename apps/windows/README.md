# Lucy for Windows

`Lucy.exe` **installs** Lucy and then becomes its **launcher**, the Windows counterpart of `lucy-tui`. [Velopack](https://velopack.io) installs and updates Lucy.exe itself.

## Usage

Download `LucyRobotics.Lucy-stable-Setup.exe` from the releases page and run it. It installs Lucy.exe, adds a Start Menu shortcut and an entry in *Apps & features*, then starts Lucy. No admin account is needed.

The `lucy-exe-dev` pre-release holds `LucyRobotics.Lucy-dev-Setup.exe`, rebuilt on every change to `apps/windows` on dev.

### First run: installer
1. Choose the workspace folder. The default is `C:\Lucy`. Paths with spaces and folders under Program Files are refused.
2. Lucy installs **pixi ≥ 0.85** if it is missing (official `install.ps1`).
3. It downloads the last release, already built: the packages in `.lucy/packages`, and a light clone of the sources. It adds the `lucy` command.

**Developer mode**, or another branch under *Advanced*, compiles Lucy instead (about 15 GB):
1. Lucy checks for, and installs if missing:
   - **Git**, installed for the current user. Lucy uses `winget Git.Git --scope user`; without winget, or if that fails, it downloads the official portable MinGit from the git-for-windows release (SHA-256 checked) into `%LOCALAPPDATA%\Programs\MinGit` and adds it to the user PATH.
   - **Python 3.9+** (`winget Python.Python.3.12`, user scope; the Microsoft Store alias is ignored)
   - **pixi ≥ 0.85** (official `install.ps1`)
   - **MSVC Build Tools** (VS 2022 BuildTools, C++ workload). Only this one asks for elevation.
2. It clones `https://github.com/Lucy-Robotics/lucy` and runs `install.py`, streaming the output. `install.py` creates the pixi environment (ROS 2 Jazzy), builds with colcon and builds the control panel.

If an install is interrupted, the next start offers to **resume** it. Cancelling stops every process the installer started.

### Afterwards: launcher
Lucy.exe starts [lucyd](../../docs/architecture/lucyd.md), sends it the commands and shows the state of its units, like `lucy-tui`. When a lucyd already serves the workspace, Lucy.exe joins it. It uses these files of the workspace:
- `.lucy/run/`: address of lucyd and one log per unit
- `.lucy/tui.json`: last robot started, shared with `lucy-tui`
- `.env` at the repo root: `DEV=` (developer install) plus variables passed to lucyd

To use it:
- Click a robot, a backend or a tool to start it, and click it again to stop it. Choosing another robot stops the first one, then starts the new one.
- Each unit gets a log tab. Lucy CLI and Console open in their own window, connected to the running robot.
- **Update** runs `lucy update`. In a compiled workspace, it runs `git pull --ff-only`, then `install.py`. It then downloads the new Lucy.exe when there is one and offers to restart Lucy on it. A line under the workspace path says when a new Lucy.exe is out. **Rebuild** runs `lucy build`, which compiles what you changed.
- **Branch**, in a compiled workspace, switches it to another branch of the repository, then runs Update. Lucy.exe follows the stable releases on `master` and the `lucy-exe-dev` builds on any other branch.
- Without a developer install (`DEV` unset), the control panel and the last emulated robot start automatically.

### Closing
Closing the window (✕, Alt+F4) asks what to do:
- **Minimize to tray** hides the window. The robot and the control panel keep running. The icon next to the clock reopens Lucy, opens the control panel, or stops everything and quits. Starting Lucy.exe again also reopens the window.
- **Stop everything and quit** stops everything Lucy started.

Logoff and shutdown stop everything without asking. Quitting works in three steps:
1. Lucy asks lucyd to shut down, which stops every unit.
2. If lucyd is still running after a grace period, Lucy sends it Ctrl+C.
3. It then terminates the process tree.

Every child runs inside a Windows Job Object with *kill on close*, so even if Lucy.exe crashes or is killed, Windows ends the whole tree.

## Windows differences from Linux
- **Gazebo is greyed out.** `gz_ros2_control` crashes on Windows.

## Files
| What | Where |
|---|---|
| Logs | `%LOCALAPPDATA%\Lucy\logs` |
| Settings (workspace path) | `%LOCALAPPDATA%\Lucy\settings.json` |
| Installed app | `%LOCALAPPDATA%\LucyRobotics.Lucy\current\Lucy.exe`, updated by `Update.exe` beside it |

## Uninstall
You can uninstall from:
- the **Uninstall** button in the launcher header,
- *Settings → Apps → Lucy*,
- or by running `Lucy.exe --uninstall`.

Lucy first stops everything it runs. It then removes the app, its Start Menu shortcut, the *Apps & features* entry and its settings. *Apps & features* removes the app only and keeps the workspace.

**Remove all** also deletes the workspace. That option is only offered when the folder really is a Lucy clone (`pixi.toml`, `install.py` and `launcher/config/launcher_config.json`). The folders are deleted once Lucy.exe has exited.

## Development
From `apps/windows/`:
```
dotnet build
dotnet test Lucy_windows.Tests
# opt-in: drive the real stack of a built workspace
set LUCY_E2E=C:\Lucy && dotnet test Lucy_windows.Tests --filter EndToEnd
# opt-in: render the screens to PNG
set LUCY_RENDER=%TEMP%\lucy-render && dotnet test Lucy_windows.Tests --filter Render
# installer, in releases\ (PowerShell)
..\..\.github\scripts\ci_pack_lucy_exe.ps1 -Channel dev
```

### Releasing
`Lucy.exe` takes the repo version from the root `version.txt`. Pushing a `vX.Y.Z` tag that matches `version.txt` runs the `lucy-exe` job of `.github/workflows/release.yml`, which tests Lucy.exe, packs it with Velopack on the `stable` channel and attaches the installer and update feed to the GitHub release. A push to dev under `apps/windows/` runs `.github/workflows/lucy-exe-dev.yml`, which replaces the `lucy-exe-dev` pre-release with a `dev` channel build. CI (`.github/workflows/ci.yml`) runs `dotnet test` on changes under `apps/windows/` and keeps the packed installer as the `Lucy-Setup` artifact.

Flags: `--install` forces the installer, and `--uninstall` uninstalls.
