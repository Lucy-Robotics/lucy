# Plan: move firmware build and flash out of `lucy_config_pipeline`

Status: proposal, nothing implemented. Written 2026-12-16.

## Why

`lucy_config_pipeline` is part of `core`, and `core` must not know a backend. Yet its
`ConfigurePipeline` action runs **validate → render → build → flash → reload**, and the build
and flash phases know RP2040 boards (picotool, UF2), Arduino Mega boards (avr-gcc, avrdude,
serial locks) and the hardware firmware workspace. Only the hardware backend can build or
flash anything; the emulator and Gazebo backends have no firmware.

Goal: the pipeline validates, renders the ROS-side outputs and asks for a reload. Building and
flashing firmware become units of the hardware backend, started explicitly.

This follows the same direction as the rest of the refactoring: a core without backend
knowledge, robot × backend data kept per folder.

## What the code does today

All paths below are relative to `modules/` unless stated otherwise.

| Where | What it knows about firmware |
|---|---|
| `core/config_pipeline/.../core/pipeline/execute.py` | Runs build and flash phases; `require_firmware_limits` aborts with "calibration requise"; `ExitStack` of mega flash locks; calls `config_store.record_flashed_preset` |
| `.../core/pipeline/build.py` (194 lines) | `run_build_phase`: cargo for RP2040, avr-gcc for Mega |
| `.../core/pipeline/flash.py` (357 lines) | `run_flash_phase`: picotool, avrdude, `mega_flash_lock`, `_wait_for_usb_serial`, `wait_uptime` through a ROS topic (`_uptime_topic`) |
| `.../core/pipeline/selection.py` | `board_build_plan`, `is_mega_board`, `mega_artifact_dir`, `all_selected_serials_empty`, `skip_mcu_reason` |
| `.../core/pipeline/generate_phase.py`, `render_phase.py` | `install_firmware_outputs` copies generated firmware C into the firmware workspace |
| `.../core/pipeline/request.py` | `PipelineRequest.boards_to_flash`, `build_only`, `simulation_only`; `PipelineResult.boards_flashed` |
| `.../ros/pipeline_msgs.py` | Converts the action goal and result, including both board fields |
| `core/msgs/action/ConfigurePipeline.action` | `boards_to_flash` (goal), `boards_flashed` (result) |
| `core/msgs/srv/GetConfig.srv`, `config_services_node.py` | Serve `flashed_config_name` and `flashed_at` |
| `core/config_store/.../store/active_meta.py`, `seeding.py` | Store `flashed_name` and `flashed_at` in `active.yaml` (`META_FIELDS`) |
| `core/config_generator/.../generate.py` (643 lines) | Generates firmware C together with the xacro and `controllers.yaml` |
| `backends/hardware/scripts/` | Already holds `firmware_flash.py`, `firmware_flash_mega.py`, `firmware_usb_access.py`, `firmware_setup.py`, `firmware_cargo_*.py`, with tests, exposed as pixi tasks |
| `control_panel/src/...` | `ConfigurePipeline.handler.ts`, `hardwareConfigTypes.ts`, `boardsToFlashGoal.ts`, `ActivateConfigureWorkflowModal.tsx`, `useActivateConfigureWorkflow.tsx`, `activateWorkflowStepTypes.ts`, `hardwareConfigDiff.ts` |

Not verified yet: how much `config_pipeline/.../flash.py` duplicates the existing
`backends/hardware/scripts/firmware_flash*.py`. Phase 1 starts by comparing them.

## Constraints

- **The SO-101 has no board to flash.** It runs `host-firmware` only. The flash path cannot be
  validated on that arm. It needs fake `picotool` and `avrdude` binaries for tests, and one
  RP2040 robot for the final validation before phase 3.
- Flashing writes to a microcontroller. It must never happen as a side effect of activating a
  config or restarting the stack.
- Flashing needs the serial port that `mcu_bridge` holds while the control stack runs.
- `lucyd` units have no `conflicts` field (see `docs/architecture/lucyd.md`, Units table).

## Decisions to take before coding

1. **Flash separate from activation, or kept in the "Activate" workflow?**
   Recommended: separate. Activating a config should never write to a microcontroller unless
   the user asks. This is a visible change in the panel.
2. **How to confirm the board came back after a flash.** Today `flash.py` waits on a ROS uptime
   topic. A pure-Python script has no ROS. Options: (a) query the host firmware maintenance
   socket, if it exposes MCU board uptime (not checked); (b) keep a thin ROS client in the
   flash tool. Recommended: (a) if the socket can carry it, otherwise (b).
3. **Where `flashed_name` / `flashed_at` live.** Options: keep them as generic metadata in the
   store, or make them backend state owned by the hardware module. The panel reads them
   through `GetConfig`, so moving them also changes that service.
4. **What `dry_run`, `build_only` and `simulation_only` become.** They are request flags of
   the pipeline today. Check each one against the panel's usage before removing it.

## Phases

### Phase 1: extract the code into the hardware backend (no behaviour change)

1. Diff `core/pipeline/flash.py` and `build.py` against
   `backends/hardware/scripts/firmware_flash.py` and `firmware_flash_mega.py`. Write down what
   is duplicated and what is only in the pipeline version.
2. Create a pure-Python package in `backends/hardware/scripts/` (name to choose, for example
   `firmware_pipeline/`) holding: board selection (`selection.py`), build, flash, USB wait,
   Mega lock. It must not import ROS.
3. Give it two command-line entry points: `firmware_build.py` and `firmware_flash.py`.
   Arguments: `--robot <package>`, `--boards <b1,b2>`, `--dry-run`. Progress goes to stdout as
   one JSON object per line (`phase`, `progress`, `detail`), errors to stderr, exit code 0 only
   on success.
4. Resolve the config directory with `lucy_config_generator.data_dir.resolve_config_dir`, as
   the rest of the project does. The hardware module therefore depends on `config_generator`,
   which is acceptable: it is pure Python and does not depend on any backend.
5. Move the matching tests from `core/config_pipeline/test/pipeline/` to
   `backends/hardware/scripts/tests/`. Use fake `picotool` and `avrdude` executables on `PATH`.
6. Leave `config_pipeline` calling its own code. Nothing changes for users.

Exit criteria: the new tools pass the moved tests; `pixi run firmware-flash` and
`firmware-flash-mega` still work; `config_pipeline` tests are unchanged and green.

### Phase 2: lucyd units in the hardware module

1. In `backends/hardware/module.toml` add:
   - `hardware.firmware-build@` (`oneshot`): runs `firmware_build.py --robot %a`. Idempotent,
     because cargo caches.
   - `hardware.firmware-flash@` (`oneshot`): runs `firmware_flash.py --robot %a`. **Not** in the
     `requires` of `control@` or `robot@`. Started by the user only.
2. The flash tool refuses to run when the serial port is held (control stack up) and says so.
   It does not assume the client stopped the stack first.
3. Decide, with decision 2, how the tool confirms the board is back.
4. Check with `lucyctl` that starting, stopping and reading the logs of both units works, and
   that a failed run leaves the unit `failed` with a readable log.

Exit criteria: from `lucyctl`, `start hardware.firmware-build@<robot>` builds and
`start hardware.firmware-flash@<robot>` flashes a test board (or the fake tools in CI).

### Phase 3: slim down the pipeline (breaking change, ships with phase 4)

1. `execute.py`: remove the build and flash phases, `require_firmware_limits`, the Mega lock
   `ExitStack`, `wait_uptime` and `record_flashed_preset`. The flow becomes
   validate → render → reload.
2. `request.py`: remove `boards_to_flash` and `boards_flashed`, and `build_only` /
   `simulation_only` according to decision 4.
3. Delete `build.py`, `flash.py` and the Mega and RP2040 parts of `selection.py`.
   `generate_phase.py` keeps only what ROS needs; `install_firmware_outputs` moves with the
   firmware tools (or stays until phase 6, if generation is not yet split).
4. `ConfigurePipeline.action` and `pipeline_msgs.py`: remove the two board fields. Rebuild
   `lucy_msgs`.
5. `config_services_node.py`, `GetConfig.srv`, `active_meta.py`: apply decision 3.
6. Update `core/config_pipeline/README.md`: the action phases are now validate → generate →
   reload, and the package does not know any backend.

Exit criteria: `lucy_config_pipeline` imports nothing about picotool, avrdude, UF2 or boards;
a grep for `picotool`, `avrdude`, `mega` and `rp2040` in `core/config_pipeline` is empty.

### Phase 4: control panel

1. Remove the board selection from the activate workflow (`ActivateConfigureWorkflowModal.tsx`,
   `useActivateConfigureWorkflow.tsx`, `activateWorkflowStepTypes.ts`, `boardsToFlashGoal.ts`).
2. Update `hardwareConfigTypes.ts` and `ConfigurePipeline.handler.ts` for the new goal and
   result shape.
3. Add a "Flash" action in the hardware configuration page that starts
   `hardware.firmware-flash@<robot>` through lucyd and follows the unit state and logs. The
   panel already talks to lucyd (`Services/lucyd/`), so reuse that client.
4. Show `flashed_name` / `flashed_at` from wherever decision 3 puts them.
5. Update the panel tests.

Exit criteria: activating a config never touches a board; the Flash action works end to end on
an RP2040 robot.

### Phase 5: cleanup

- Docs: `core/config_pipeline/README.md`, `docs/core/architecture/pipeline_shm.md`,
  `docs/HARDWARE_CHEATSHEET.md`, `backends/hardware/README.md`.
- pixi tasks (`firmware-flash`, `firmware-flash-mega`) point at the new tools.
- CI scripts that mention the pipeline's flash phase.
- Remove dead tests and fixtures left in `config_pipeline/test/`.

### Phase 6 (optional, later): split firmware generation out of `config_generator`

`generate.py` produces the firmware C together with the xacro and `controllers.yaml`. Firmware
C is hardware-only, so it should move to the hardware backend too, and the build unit would
call it. This is a separate refactoring: do not mix it into phases 1 to 5.

## Order and risk

| Phase | Risk | Can ship alone |
|---|---|---|
| 1 | Low: additive | Yes |
| 2 | Low: additive | Yes |
| 3 | **High**: breaks the action contract | No, together with 4 |
| 4 | Medium: changes the activate workflow | No, together with 3 |
| 5 | Low | Yes, after 3 and 4 |
| 6 | Medium | Independent |

Stop after phase 2 and nothing is broken. Do not start phase 3 before a real flash has been
validated on an RP2040 robot through the new units.

## Related cleanups, tracked separately

These came up while reading the code and are independent of this plan:

- `calibration/lucy_calibration/sim_backend.py` is only used by tests: move it to
  `calibration/test/`, and merge it with the fake in `conftest.py`.
- `addons/teleop_leader/ros/lucy_teleop/leader_node.py:13` imports `lucy_calibration.store`,
  which no longer exists since the config store was extracted.
- `calibration/package.xml` still describes a "Calibration config store".
- `config_pipeline` and `calibration_node` both seed the config directory; one of them should
  own it.
- The calibration session journal (`.calibration_session.yaml`) survives a normal restart after
  a successful apply and shows "calibration interrupted"; fix at startup.
- Removing `lucy_bringup` and `lucy_control_supervisor` is a larger migration that depends on
  lucyd reaching parity (see `docs/architecture/lucyd.md`, status: proof of concept). The
  supervisor also carries the control gate and `/lucy_control/restart`, which `config_pipeline`
  uses to reload.
