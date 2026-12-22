# launcher

The Control Center (tmux and curses) that starts and stops the stack, with its config, shell scripts and tests.

## Commands

From the monorepo root:

```sh
pixi run -e default workspace-test
python3 Lucy.py
./launch_lucy.sh
```

`workspace-test` runs `launcher/tests` among other suites, and needs no build. `launcher/pytest.ini` sets the plugin options.

## Layout

- `__main__.py`, `tui.py`, `apply.py`, `state.py`, `supervisor_state.py`, `stack_status.py`: the Control Center
- `config/launcher_config.json`: the stack commands and readiness checks (copy `launcher_config.json.local.example` for a local override)
- `scripts`: shell helpers (`dds_env.sh`, `detect_jetson.sh`, `port_open.sh`, `gz_rendering_env.sh`)
- `tests`: pytest unit tests, one file per launcher part
- `Lucy.py`, `launch_lucy.sh`, `.env.example` (repo root): entry points and the port defaults `PORT_ROSBRIDGE` and `PORT_CONTROL_PANEL`

## Always

- Never move, torque-enable or take control of a real robot. Do not pick Hardware in the launcher or run `pixi run hardware`.
- Leave these to CI in `.github/scripts`: `ci_tmux_launcher_smoke.sh`, `ci_tui_launch_test.py`, `ci_panel_e2e_test.py`, `ci_core_bringup_test.py`, `ci_panel_checks.py`, `ci_panel_viewer.py`, `ci_stack.py` and `ci_tui_driver.py`. They start the stack, overwrite `.env` or kill tmux sessions. `ci_colcon_test.sh` and `ci_colcon_test.py` are safe: they back `pixi run test-only`.
- Task names in `pixi.toml` (`core`, `gazebo`, `gazebo-headless`, `hardware`, `control-panel`, `panel-build`, `panel-prod`, `panel-dev`) are used by `config/launcher_config.json`, `Lucy.py`, CI and `apps/windows`. Search them before renaming one.
- Ports 9090 and 4004 appear in `config/launcher_config.json`, `.env.example` and `Lucy.py`, which prints them.
- Add a test in `tests` for each change to a launcher module.
