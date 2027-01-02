# installer

The helpers behind `install.py` and the `lucy` command: module catalog, host toolchain checks and colcon build helpers, with their tests.

## Commands

From the monorepo root:

```sh
pixi run -e default workspace-test
pixi run -e full test-only
pixi run -e full doctor
python3 install.py --skip-build
```

`workspace-test` runs the pytest suites of `installer`, `launcher`, `.github/scripts`, `modules/backends/hardware/scripts` and `modules/drivers/control_chain/scripts`, and needs no build. `installer/pytest.ini` sets the plugin options.

## Layout

- `install.py` (repo root), `installer.py`, `lucy_cli.py`: install entry points
- `host`: host toolchain checks (AVR, disk space, EGL driver, interpreter, system ROS)
- `macos`, `android`: platform-only helpers
- `completions`: bash and zsh Tab completion of `lucy`, copied to the user completion folders by `install.py`
- `modules.json`, `default_modules.json`: module catalog and its defaults
- `gen_modules.py`: generates `modules.json` and the pixi features and environments from the `module.toml` files
- `module_manifest.py`: what a `module.toml` may hold
- `lucy_cli.py`, `lucy_start.py`, `lucy_dev.py`, `running_lucy.py`: the `lucy` command. `place.py` tells if the clone runs on packages or was compiled
- `user_modules.py`, `module_commands.py`: the modules the user wrote or added from Git
- `uninstall.py`: `lucy uninstall`, and what the Uninstall button of Lucy.exe removes outside the workspace. `own_work.py`: what a clone holds that is nowhere else
- `clones.py`: the Lucys of this computer, which share the `lucy` command and the home folder
- `env_file.py`: reads the `.env` of a clone
- `new_module.py`, `examples`: `lucy new` and the modules it copies
- `packages.py`: a clone on its packages, compiles only what has none or changed
- `prebuilt`: how these packages are made, and `panel_build.py`, which builds the panel again when an interface changed
- `module_sizes.py`: the size of each module, which the Manage windows show, from the Pixi lock and `extraction_ratios.json`. Measure these ratios again with `prebuilt/extraction.py` when `pixi.lock` gets new large packages
- `colcon_prune_stale.py`, `pixi_colcon_build.py`: colcon build helpers. `pixi_install.py`: `pixi install` with a count of the packages
- `tasks.py`: the install task graph; `lanes.py`: the `log` and `run_command` of each task running in parallel; `captured_command.py`: a command run with its output captured; `progress.py`: the live display; `terminal_text.py`: text widths and ANSI
- `tests`: pytest unit tests, one file per script

## Always

- Never move, torque-enable or take control of a real robot. Do not run `pixi run hardware`.
- `installer/modules.json` and the generated parts of `pixi.toml` come from `gen_modules.py`. Edit a `module.toml`, then regenerate.
- Platform-only code stays in `macos` or `android`. A new check on the host goes in `host`.
- Task names in `pixi.toml` are used by `launcher/config/launcher_config.json`, `Lucy.py`, CI and `apps/windows`. Search them before renaming one.
- A change to the `lucy` command works in a clone on packages and in a compiled one: `tests/test_lucy_parity.py` and `tests/test_lucy_start.py` run each test in both.
- Add a test in `tests` for each change to a script.
