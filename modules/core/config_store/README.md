# lucy_config_store

Owns the truth config files under `~/.local/share/lucy`: the `ConfigStore` that reads and writes them (`active.yaml`, `configs/`, `backups/`, adapter bindings) and the seeding from the robot's `robot_definition.yaml`.

Opening a store (`lucy_config_store.store_paths.open_robot_store`) seeds the truth dir, and reseeds it, backing up the previous `active.yaml`, when the definition changes (`lucy_config_store.seeding`). `lucy_config_generator` never writes the truth dir.

Every change to `active.yaml` or to the `default` preset takes `config_lock.configuration_lock`, which raises `LockBusy` at once when another process, or another part of this one, holds it. The `*_unlocked` methods are for a caller that already holds it. Seeding takes it only when it has something to write: it waits up to 5 seconds for another start to finish, then raises `LockBusy`. When only `configs/default.yaml` needs restoring and the lock is held, that waits for the next start.

Depends on `lucy_config_generator` only. `lucy_config_pipeline` and `lucy_calibration` depend on this package, never the reverse.

## Layout

| Path | Role |
|------|------|
| `store/` | `ConfigStore` over the truth dir |
| `config_lock.py` | the lock of one configuration directory |
| `seeding.py` | seed and reseed from `robot_definition.yaml` |
| `store_paths.py` | `open_robot_store` |

The package is pure Python: it imports no ROS package, `lucy_calibration` or `lucy_config_pipeline`, and `test/test_core_is_ros_free.py` enforces it.

Tests: `colcon test`, or `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pixi run pytest modules/core/config_store/test -p pytester -p python -p terminal`.
