# Config pipeline and SHM

Package-level detail for the packages under `modules/core/`.

**System overview:** [`docs/architecture/overview.md`](../../architecture/overview.md)  
**Firmware paths:** [`modules/backends/hardware/docs/architecture/firmware.md`](../../../modules/backends/hardware/docs/architecture/firmware.md)  
**Index:** [README.md](README.md)

## Pipeline phases

```mermaid
%%{init: {"theme": "base", "themeVariables": {"darkMode": true, "background": "#0d1117", "mainBkg": "#21262d", "primaryColor": "#21262d", "primaryTextColor": "#f0f6fc", "primaryBorderColor": "#00FF41", "secondaryColor": "#161b22", "secondaryTextColor": "#f0f6fc", "secondaryBorderColor": "#00FF41", "tertiaryColor": "#161b22", "tertiaryTextColor": "#f0f6fc", "tertiaryBorderColor": "#00FF41", "lineColor": "#00FF41", "textColor": "#f0f6fc", "nodeTextColor": "#f0f6fc", "edgeLabelBackground": "#161b22", "clusterBkg": "#0d1117", "clusterBorder": "#00FF41", "titleColor": "#f0f6fc"}}}%%
flowchart LR
  V["VALIDATE"] --> G["GENERATE"]
  G --> B["BUILD"]
  B --> F["FLASH"]
  F --> R["RELOAD"]
  linkStyle default stroke:#00FF41,stroke-width:2px
```

When each phase runs: [config pipeline README](../../../modules/core/config_pipeline/README.md#phases).

| Phase | Output |
|-------|--------|
| VALIDATE | schema + URDF cross-check |
| GENERATE | ros2_control xacro, `controllers.yaml`, per-board firmware YAML |
| BUILD | UF2 for Servo2040 and/or host `firmwares/host` when that package exists |
| FLASH | `picotool load` by `serial_id` (RP2040 only) |
| RELOAD | restart control so URDF + controllers reload |

## Packages and data flow

| Package | Role |
|---------|------|
| `lucy_config_generator` | pure Python; reads the truth dir (`~/.local/share/lucy`) or `robot_definition.yaml`, writes only the cache (`~/.cache/lucy`) |
| `lucy_config_store` | pure Python; owns the truth dir: `ConfigStore` seeds it from `robot_definition.yaml` (and reseeds when the definition changes) when a node opens the store |
| `lucy_calibration` | the calibration rules, session and `calibration_node`; uses the store from `lucy_config_store` |
| `lucy_config_pipeline` | `modules/core/` (pure, `run_pipeline`) and `ros/` (nodes, action server); uses the store from `lucy_config_store` |

Dependency direction: `lucy_config_pipeline` -> `lucy_config_store` -> `lucy_config_generator`, and `lucy_calibration` -> `lucy_config_store`. The generator never writes the share dir.

## Generator outputs

| `board_class` | Firmware crate |
|---------------|----------------|
| `internal_servo_only` | `firmwares/rp2040_servo2040` |
| `internal_servo_i2c_pwm` | `firmwares/rp2040_servo2040` |
| `bus_servo_only` | `firmwares/rp2040_servo2040` (`HAS_BUS` → UART0 Feetech) |

All Servo2040 profiles share one board crate; banks gate on YAML/`GENERATED_HAS_*`.

## End-to-end path (f32 SHM)

`joint_state_broadcaster` is a **controller** under `controller_manager` (not a child of the HI). It publishes `/joint_states` from HI **state interfaces**; the HI does not publish that topic.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"darkMode": true, "background": "#0d1117", "mainBkg": "#21262d", "primaryColor": "#21262d", "primaryTextColor": "#f0f6fc", "primaryBorderColor": "#00FF41", "secondaryColor": "#161b22", "secondaryTextColor": "#f0f6fc", "secondaryBorderColor": "#00FF41", "tertiaryColor": "#161b22", "tertiaryTextColor": "#f0f6fc", "tertiaryBorderColor": "#00FF41", "lineColor": "#00FF41", "textColor": "#f0f6fc", "nodeTextColor": "#f0f6fc", "edgeLabelBackground": "#161b22", "clusterBkg": "#0d1117", "clusterBorder": "#00FF41", "titleColor": "#f0f6fc"}}}%%
flowchart TB
  Clients["Clients"]
  CM["controller_manager"]
  HI["LucySystemHardware"]
  SHM["POSIX_SHM_f32"]
  LinuxFW["firmwares_linux"]
  Bridge["host_to_MCU_bridge"]
  FW["rp2040_servo2040"]
  JS["joint_state_broadcaster"]

  Clients -->|"trajectory"| CM
  CM <-->|"cmd / state ifaces"| HI
  CM --> JS
  JS -->|"/joint_states"| Topic["/joint_states"]
  HI <-->|"f32 rad + seq"| SHM
  SHM <-->|"SO101 USB Feetech"| LinuxFW
  SHM <-->|"not_on_MCU"| Bridge
  Bridge <-->|"CDC_or_serial"| FW
  linkStyle default stroke:#00FF41,stroke-width:2px
```

The segment is a header of counters, then one `f32` column of `max_actuators` values per quantity. [`shm_layout.toml`](../../../modules/backends/hardware/common/shm_layout.toml) lists the fields, their offsets and the order of the columns. `generate_shm_layout.py` writes the constants of C++, Rust and Python from it, and a workspace test fails when one of the generated files is stale.

| Item | Notes |
|------|--------|
| Segment | `/{node_name}` (sanitised HI `node_name`) |
| Angle encoding | **`f32` radians** in SHM; YAML / HI joint space also radians |
| Host Feetech | `firmwares/host` mmaps SHM → USB serial STS (SO-ARM101) |
| Servo2040 | Host↔MCU bridge carries commands; **UF2 never mmaps POSIX SHM** |
| Layout check | The plugin writes `layout_version` last; a bridge built with another layout refuses the segment and leaves the motors alone |

## Related

- Control-panel overview: [`control_panel/docs/architecture/overview.md`](../../../control_panel/docs/architecture/overview.md)
- Firmware: [`modules/backends/hardware/docs/architecture/firmware.md`](../../../modules/backends/hardware/docs/architecture/firmware.md)
- Pipeline README: [`modules/core/config_pipeline/README.md`](../../../modules/core/config_pipeline/README.md)
- Calibration README: [`modules/core/calibration/README.md`](../../../modules/core/calibration/README.md)
- Generator README: [`modules/core/config_generator/README.md`](../../../modules/core/config_generator/README.md)
