# lucy_config_pipeline

> Architecture (system): [`docs/architecture/overview.md`](../../../docs/architecture/overview.md).  
> Package charts: [`docs/core/architecture/pipeline_shm.md`](../../../docs/core/architecture/pipeline_shm.md).

Service/action layer for the hardware config workflow.

- Config store operations on the robot's hardware directory (`active.yaml`, `configs/*.yaml`,
  backups; see [Where the config lives](#where-the-config-lives))
- Validation (schema + URDF cross-check)
- `ConfigurePipeline` action phases: **validate → generate → build → flash → reload**

### Layout

- `lucy_config_pipeline/core/`: pure Python, no ROS import. `core/pipeline/` holds the phases (validate, generate, build, flash), `core/validation.py` the schema and URDF checks.
- `lucy_config_pipeline/ros/`: the nodes (config services, client registry, robot select, power monitor) and the `ConfigurePipeline` action server, which only adapts ROS types to the core.

`core.pipeline.execute.run_pipeline(request, *, paths, config_store, progress, reload, wait_uptime, build_timeout_seconds, log_error, cancelled, active_backend)` runs the phases and returns a `PipelineResult`. `request` is a `PipelineRequest`, `paths` a `PipelinePaths`, `active_backend` the name of the backend that the reload restarts (or `None`), and `progress`, `reload`, `wait_uptime`, `log_error` and `cancelled` are callbacks, so it runs without rclpy.

The config store (`ConfigStore`) comes from `lucy_config_store`, which owns the truth dir and its seeding. This package depends on `lucy_config_store`, which depends on `lucy_config_generator`. It does not depend on `lucy_calibration`.

### Phases

| # | Phase | Runs when | What it does |
|---|-------|-----------|--------------|
| 1 | **VALIDATE** | always | schema + URDF cross-check on the YAML |
| 2 | **GENERATE** | always, but `dry_run` and `build_only` leave the cache unchanged | runs the `stack` command of the backends the run needs (see below) into a temporary folder, which refuses a configuration they cannot render, then renders the firmware tables. The robot package and the files of the running stack are never written to |
| 3 | **BUILD** | hardware apply and `build_only`; skipped when every selected `serial_id` is empty (Linux host included) | builds the firmware of each selected board; a hardware apply leaves out those without a `serial_id`. One failed board stops the run before any flash |
| 4 | **FLASH** | hardware apply; skipped when every selected `serial_id` is empty | flashes each selected board that has a `serial_id` (see below). Every one of them must be confirmed, else the run fails |
| 5 | **RELOAD** | hardware apply and `simulation_only`, once, after every earlier phase succeeded | calls `/lucy_control/restart` so `robot_state_publisher` + `ros2_control` re-read URDF + controller YAML; under lucyd it restarts the backend's `stack@`, Gazebo included |

- `dry_run` wins over the other flags and has no effect on the robot, the cache or the firmware. Without it, `build_only` with `simulation_only` is refused.
- **Stale preset**: hardware apply and `simulation_only` use the active configuration only, frozen once for validation, renders, firmware and cache. An empty `mapping_file` means the active one. A preset must match its name and content (`meta:`, comments and key order are ignored), a YAML path its content. Otherwise the run is refused before any write and never activates anything: activate the preset again. When `active.yaml` does not match the current robot definition, activating is not enough: restart the configuration service, which reseeds it, then calibrate again if needed. `dry_run` and `build_only` accept a preset that is not active.
- **Limit**: the panel sends three separate requests (dry run, activate, apply) without a revision token. A preset saved and activated again under the same name between two of them is applied without having been checked by the dry run.
- **Flash marker** (`flashed_name`, `flashed_at` in `active.yaml`): cleared just before the first write, and set again only when every board of the robot with a `serial_id` was confirmed in the same run. A partial selection leaves it empty.
- **Failures**: `boards_flashed` keeps the boards confirmed before the failure. A USB or uptime timeout means the flash is not confirmed; the board may have been written. A failed reload after a complete flash keeps the marker.
- **Cancel**: checked before each phase and before each board. A backend that renders its files is stopped, a running build or flash command finishes, no later step starts, and the goal ends as canceled. After the last flash, only the reload is skipped.

### Backends rendered

The pipeline runs `python -m lucy_<backend>.stack <robot folder> <temporary folder> --config <file>` (`core/pipeline/backend_stack.py`). A failure stops the run before any build, flash or reload and shows the error lines of the command. The files the robot runs on are written later, by `<backend>.urdf@` during the reload.

| Request | Active backend known to lucyd | No lucyd (legacy reload), `backend:=` of the launch |
|---------|-------------------------------|--------------------------|
| hardware apply, `dry_run` | the active one, then `hardware` (once if it is the active one) | the same with the backend of the launch |
| `simulation_only`, with or without `dry_run` | the active one | the backend of the launch |
| `build_only` | `hardware` | `hardware` |

- The active backend is the prefix of the unit the reload restarts, `<backend>.stack@<instance>`. When lucyd is used but cannot name it, a run that reloads is refused before any phase, and a `dry_run` goes on without it. Without lucyd it is the `backend` argument of `config_pipeline.launch.py`, which `lucy.launch.py` fills; empty, none is active. A `dry_run` renders in a temporary cache.
- `hardware` is rendered whenever firmware is, because it checks the generated limits against the calibration. Without the hardware module it is skipped when no firmware is built (`dry_run`, or every selected `serial_id` empty), and a request that builds firmware is refused.
- The command has 180 s, and a cancel stops it.

### Locks

Two locks between processes, both refused at once with a readable message when busy, and freed by the system when their holder dies:

| Lock | One per | Held by |
|------|---------|---------|
| Configuration (`.config.lock`) | configuration directory | hardware apply and `simulation_only`, from before `active.yaml` is read until the reload returns; `config/activate`, `config/delete`, `config/save` with `activate`, a save of `default`, seeding, and `apply_lerobot_calibration.py` |
| Firmware (`.firmware.lock`) | firmware `source_dir` | hardware apply and `build_only`, from the board tables to the last flash (released before the reload, or at the end of the run when it flashes an Arduino Mega), and `pixi run firmware-flash-mega` |

- Always taken in this order: configuration, firmware, then the cache lock of each backend. `dry_run` takes none; `simulation_only` and runs whose boards all have an empty `serial_id` do not take the firmware lock and install no board table.
- Reading, and saving any preset other than `default`, stay possible during a run: the calibration wizard never loses its result.
- The processes restarted by the reload do not need the configuration lock, unless the robot definition changed. See `lucy_config_store` for seeding under a held lock.
- **Limit**: an editor or script that writes `active.yaml` directly ignores the lock. The run checks the active name and content again before the first flash, before it writes the flash marker and before the reload. If they changed, it stops, keeps the confirmed boards and reports the state as not confirmed. A write between one of these checks and the next step is not seen. Other firmware builds (`firmware-build-*`, `colcon`, `make`) do not take the firmware lock.

Decoupling **GENERATE** from **BUILD** is what lets the LCP "SIMULATION ONLY" toggle update URDF limits and ros2_control wiring without a firmware build.

## Flash phase (RP2040)

After a successful build, each selected board with a non-empty `serial_id` is flashed using:

- `picotool load <uf2> -x -f --ser <serial_id>` - **no sudo by default**.
  `-x` executes the image after load (required when flashing from BOOTSEL so the
  board leaves RPI-RP2 and enumerates CDC). Install USB access once via
  `pixi run firmware-setup` (udev + optional passwordless sudoers). Force sudo
  only if needed: `LUCY_PIPELINE_FLASH_USE_SUDO=1` (uses `sudo -n`).
- Firmware uses Raspberry Pi USB VID ``0x2e8a`` with a picotool Reset
  interface so **reflash does not need BOOTSEL** (`picotool load -x -f --ser …`).
  Boards still on legacy Custom VID ``16c0`` need **one** BOOTSEL flash to
  upgrade, then subsequent flashes are hands-free.
- **`serial_id` in YAML is only ever the Pico flash unique id** (same as `picotool info`
  `flash id`, e.g. `E6617C93E3858429`), never a USB adapter's (see `calibration.adapter_serial`). Firmware exposes that string as the USB
  CDC serial; flash success is **not** “picotool printed 100%” alone.
- Optional pause after load (default **2 s**, env `LUCY_PIPELINE_FLASH_POST_LOAD_DELAY_SEC`,
  set `0` to disable) before polling USB.
- Wait (default **30 s**, env `LUCY_PIPELINE_FLASH_WAIT_SEC`) until USB CDC whose
  by-id / port metadata contains `serial_id` reappears.
- Verify the board answers a link health read (up to **30 s**,
  env `LUCY_PIPELINE_FLASH_UPTIME_WAIT_SEC`).

Shell aliases must use a **full path** to the `.uf2` or **`cd`** to the firmware `build/` directory first.

### Pico USB access (no interactive sudo during flash)

Run once (prompts for your password during setup only):

```bash
pixi run firmware-setup
# or explicitly, from the repo root:
python modules/backends/hardware/scripts/firmware_usb_access.py
```

That installs (Linux):

1. **udev** rules (`/etc/udev/rules.d/99-lucy-pico.rules`) for vendors `2e8a`
   (Pico BOOTSEL) and `16c0` (Lucy Custom Servo2040 CDC) so `picotool` and
   `ttyACM*` are usable without root.
2. **dialout** membership when that group exists (log out/in afterward).
3. Optional **passwordless sudoers** for the `picotool` on your `PATH` (fallback;
   pipeline prefers non-sudo).

On Windows / macOS the same Python entrypoint documents local tooling (no udev);
pipeline flash already runs `picotool` without sudo there.

Then check:

```bash
# Pico in BOOTSEL:
picotool info -a
# After firmware is running:
ls /dev/serial/by-id/
```

NixOS / read-only `/etc`: the installer writes the same rules to
**`/run/udev/rules.d/99-lucy-pico.rules`** (tmpfs - lasts until reboot). No
`configuration.nix` change required; re-run `python modules/backends/hardware/scripts/firmware_usb_access.py`
after reboot (one sudo). Optional persistent Nix snippet is printed by the script
if you later want `services.udev.extraRules`.

Env: `LUCY_PIPELINE_FLASH_TIMEOUT_SEC` (default **120**) caps each `picotool …` subprocess.
`LUCY_FIRMWARE_SETUP_SKIP_UDEV=1` skips udev during firmware-setup (CI).
`LUCY_FIRMWARE_SETUP_INSTALL_UDEV=1` forces udev install in non-interactive shells.

## Services

- `config/list` (`lucy_msgs/srv/ListConfigs`)
- `config/get` (`lucy_msgs/srv/GetConfig`)
- `config/save` (`lucy_msgs/srv/SaveConfig`)
- `config/activate` (`lucy_msgs/srv/ActivateConfig`)
- `config/delete` (`lucy_msgs/srv/DeleteConfig`)

## Action

- `configure_pipeline` (`lucy_msgs/action/ConfigurePipeline`)

## Launch

```bash
ros2 launch lucy_config_pipeline config_pipeline.launch.py robot_package:=inmoov_urdf
```

Optional: pass `config_dir:=/abs/path/to/hardware` to use another hardware directory.

## Where the config lives

The pipeline never writes to the robot package. Three places, three roles:

| Role | Where | Content |
|------|-------|---------|
| **Definition** (read-only, versioned) | robot package `config/robot_definition.yaml` | boards, actuators, pins, servo types, actuator models, cameras, firmware, `generated_files`. **No** physical limits (`offset`, `limit_min`, `limit_max`, `default`) |
| **Source of truth** (user data, back it up) | `<data>/robots/<robot_package>/hardware/` | `active.yaml` (definition + calibration + `definition:` and `meta:` blocks), `configs/`, `backups/`, `adapter_bindings.yaml`, `.calibration_session.yaml` |
| **Derived** (safe to delete) | `<cache>/robots/<robot_package>/` | one folder per backend (`emulator/`, `hardware/`, `gazebo/`): `<backend>.xacro`, `controllers.yaml`, `joint_limits.yaml` (robots with stock limits), `source.yaml`, `.stamp`; `firmware/`: per-board config |

`<data>` is `$LUCY_DATA_DIR`, else `$XDG_DATA_HOME/lucy`, else `~/.local/share/lucy`.
`<cache>` is `$LUCY_CACHE_DIR`, else `$XDG_CACHE_HOME/lucy`, else `~/.cache/lucy`. The simulator
meshes are in `<cache>/meshes`, or in `$LUCY_SIM_MESHES_DIR` when it is set.
`$LUCY_CONFIG_DIR` (or the `config_dir` launch argument) replaces `hardware/` outright; its
derived files then go to `<cache>/custom/<hash>/`. `lucy.launch.py` exports `LUCY_CONFIG_DIR`
for every node it starts. The resolution lives in `lucy_config_generator.data_dir`.

- **Seeding**: when `active.yaml` is missing, it is written from the robot definition, stamped
  `definition: {package, hash}`. `configs/default.yaml` always follows the definition. When the
  definition changes (its hash no longer matches), `active.yaml` is backed up to `backups/` and
  reseeded, without merging: recalibrate. The actuator models (`model:`) are the exception: they are always
  read from the definition, so declaring another one keeps the calibration.
- **Every launch** (`lucy.launch.py`, the robots' `control` launch, the `<backend>.urdf@` units) uses the
  files of its backend: `<cache>/.../<backend>/` is rendered again only when `active.yaml` (minus `meta:`),
  the package or a template changed, then `ros2_control_dir:=` and `joint_limits_file:=` are passed to the
  robot's xacro. Without `ros2_control_dir` the xacro is the bare description (joint preview, tests, Gazebo).
- **Uncalibrated real robot**: until every enabled actuator has its four physical limits, the
  control supervisor starts `robot_state_publisher` only, plus the firmware bridge (torque off)
  for robots whose `control.launch.py` sets `bridge_when_uncalibrated:=true` (SO-ARM101, for the
  calibration wizard). Its restart answer starts with `calibration requise`. Mock and Gazebo
  start with placeholder limits. The panel's editor lists the actuators still missing limits.
- **Start over**: `rm -r ~/.local/share/lucy/robots/<robot_package>`, then recalibrate.
  `rm -r ~/.cache/lucy` is always safe. Configs from before this layout are not migrated.

## Calibration

The calibration wizard and arm identification run in `calibration_node`, owned by `lucy_calibration`. The hardware backend starts it (`hardware.calibration@`); this package's launch file does not.
