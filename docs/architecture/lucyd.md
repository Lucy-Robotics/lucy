# lucyd: module daemon

`lucyd` runs the programs of the installed modules as **units**, the way systemd runs services.
It is a ROS-agnostic, non-interactive Rust daemon (`apps/lucyd/`) for Linux, Windows and macOS.
Clients talk to it over TCP, and browsers over a WebSocket (see [Protocol](#protocol)).
Status: proof of concept, next to `lucy_bringup` and the supervisor.

**UML Component (package context)** - lucyd, its clients and the processes it runs.

```mermaid
%%{init: {"theme": "base", "darkMode": true, "themeVariables": {"primaryColor": "#21262d", "mainBkg": "#21262d", "primaryTextColor": "#f0f6fc", "nodeTextColor": "#f0f6fc", "lineColor": "#00FF41", "primaryBorderColor": "#00FF41", "clusterBorder": "#00FF41"}}}%%
flowchart LR
  subgraph clients [Clients]
    tui[lucy-tui]
    ctl[lucyctl]
    panel[control panel / UNITS tab]
  end
  subgraph daemon [lucyd]
    registry[Registry]
    engine[Engine]
    tcp[Server, TCP]
    ws[Server, WebSocket]
  end
  manifests["module.toml units"]
  catalog["modules.json + installed.json"]
  procs["Unit processes (ros2 run, xacro, ...)"]
  tui -->|"JSON lines, 127.0.0.1:7420"| tcp
  ctl -->|"JSON lines, 127.0.0.1:7420"| tcp
  panel -->|"JSON frames, ws://127.0.0.1:7421 via the Vite proxy"| ws
  tcp --> engine
  ws --> engine
  engine --> registry
  catalog -.-> registry
  manifests -.-> registry
  engine -->|"spawn, stop, kill group"| procs
  linkStyle default stroke:#00FF41
```

## Units

Each module declares its units in its own `module.toml`, under `[units.<name>]`.
A unit is named `<module>.<name>`, for example `core.rsp@`.

| Field | Meaning |
|-------|---------|
| `type` | `service` (long-running process), `oneshot` (active once it exits 0), `target` (groups units, no process) or `timer` (starts another unit on a schedule, no process) |
| `exec` | Command line, a list of strings |
| `requires` | Hard dependencies: started with the unit; when one fails or stops, the unit stops |
| `wants` | Soft dependencies: started with the unit, their failure is tolerated |
| `after`, `before` | Start order only, between units of the same job; in a `target`, `requires` and `wants` imply `after` |
| `env`, `cwd` | Environment added to lucyd's own, working directory (default `%m`) |
| `restart`, `restart_sec` | `no`, `on-failure` or `always`; delay in seconds (default 1) |
| `relaunch` | `false` on a template: after a lucyd crash the instance's leftovers are killed but it is not started again (default `true`; `hardware.robot@` sets it, a robot may move) |
| `resources` | `tcp_ports = 1` allocates one port per unit and instance (`%p`; more than 1 is refused), `exclusive = [...]` values two instances may not share |
| `stop_timeout` | Seconds between the terminate signal and the kill (default 10) |
| `ready` | `{ tcp = <port> }` or `{ exec = [...] }`, plus `timeout` (default 30 s): the service stays `activating` until the probe passes |
| `description` | Shown by the clients |
| `tags` | Labels clients group units by (`["robot"]`, `["tools"]`); an instance has its template's. `lucy-tui` shows one Launch section per tag |
| `unit`, `on_active_sec`, `on_unit_active_sec`, `on_unit_inactive_sec` | Timers only, see below |

A tag declared `exclusive` at the top of a `module.toml` allows at most one running unit with
that tag per instance: lucyd refuses to start `lucy.hardware@arm` while `lucy.emulator@arm` is
not inactive (a robot runs on one backend at a time). Any module may declare it.

```toml
[tags.robot]
exclusive = true
```

A name ending in `@` is a **template**. Starting `core.rsp@so_arm101_urdf` instantiates it with
`%i = so_arm101_urdf`, and `%i` carries over into its dependencies.

| Specifier | Value |
|-----------|-------|
| `%i` | Instance (templates only) |
| `%n` | Full unit name |
| `%m` | Module folder |
| `%w` | Workspace root |
| `%t` | Runtime folder, `.lucy/run` |
| `%%` | A literal `%` |

## Timers

A `timer` unit starts another unit later, and again and again. It is started and stopped like any
unit, and is `active` while it is armed. Starting it does not start its `unit`.

```toml
[units.refresh]
type = "oneshot"
exec = ["%w/scripts/refresh.sh"]

[units.refresh-timer]
type = "timer"
unit = "core.refresh"
on_active_sec = 30
on_unit_active_sec = 600
```

| Key | The unit starts... |
|-----|--------------------|
| `on_active_sec` | this many seconds after the timer became active |
| `on_unit_active_sec` | this many seconds after `unit` last became active |
| `on_unit_inactive_sec` | this many seconds after `unit` last went down, cleanly or not |

At least one of the three is required. When several apply at start, the earliest wins. Afterwards a change of `unit` matching a key
replaces the pending trigger. `on_unit_*` also count from the state `unit` is in when the
timer starts. Repeats take at least 0.1 s.

When the timer elapses, a unit that is down is started, and a `oneshot` that already ran is restarted
(it stays `active` once done). A unit that is running or changing state is left alone and tried again
after `on_unit_active_sec`, or `on_unit_inactive_sec` when only that one is set. A `unit` that fails
to start does not arm `on_unit_active_sec` again: use `on_unit_inactive_sec` for a retry.
A timer cannot start itself or another timer. `get` shows the delays and the time left.
The timer's log, in `get`, says each time it started its unit or skipped it.

`lucyd check` (`pixi run lucyd-check`) validates every manifest: unknown keys and references,
bad specifiers, dependency or ordering cycles.

## Unit states

**UML State machine (one unit)** - `fsm.rs`, a pure function from (state, event) to (state, actions).
A `target` and a `timer` only use `Inactive`, `Active` and `Failed`.

```mermaid
stateDiagram-v2
  [*] --> Inactive
  Inactive --> Activating: start
  Failed --> Activating: start
  Activating --> Active: spawned, ready probe passed, or oneshot exited 0
  Activating --> Failed: spawn failed, exited, ready timeout
  Active --> Deactivating: stop
  Activating --> Deactivating: stop
  Deactivating --> Inactive: exited
  Deactivating --> Failed: exited after a dependency failed
  Active --> AutoRestart: exited, restart policy matches
  Activating --> AutoRestart: exited, restart policy matches
  AutoRestart --> Activating: restart_sec elapsed
  AutoRestart --> Inactive: stop
  Failed --> Inactive: stop
```

Jobs (a start waiting for its dependencies) are kept apart from the unit states, in the scheduler.
The daemon itself only has `loading`, `running` and `shutting down`.

On Unix every service runs in its own process group: stop sends `SIGTERM` to the group, then
`SIGKILL` after `stop_timeout`. On Windows each service gets a Job Object, terminated as a whole.
Output goes to `.lucy/run/logs/<unit>.log`; `get` returns the last lines.

## Protocol

One JSON object per message. A request carries an `id`, echoed by its response.
The same messages travel over two transports, with the same session logic
(`session.rs`) behind a `Transport` trait (`transport.rs` for TCP, `ws.rs` for WebSocket):

- **TCP**, one JSON object per line, for `lucy-tui` and `lucyctl`;
- **WebSocket**, one JSON object per text frame, for browsers. The control panel reaches it
  through the Vite proxy `^/lucyd` (`control_panel/vite.config.ts`).

| Command | Reply |
|---------|-------|
| `hello {proto}` | Daemon version, protocol, workspace, phase |
| `list` | Modules with their units, state and job |
| `get {unit}` | Definition, pid, exit code, dependencies and dependents, log tail |
| `tree {unit}` | Recursive dependency tree |
| `start`, `stop`, `restart {unit}` | Done once the job is queued, not once it has finished: clients poll `list` until the unit is `active` with no job. `restart` of a target relaunches its running dependents and the members nothing outside needs (oneshots are replayed, so generated config is rebuilt); a stopped instance must be started again with its argument |
| `reload` | Reread the manifests |
| `subscribe` | Done; then `state`, `reloaded` and `shutting_down` events on the same connection |
| `shutdown` | Done once every unit has stopped |

Events only carry changes: a client subscribes, then lists.
The daemon writes its TCP address to `.lucy/run/lucyd.addr` and its WebSocket address to
`.lucy/run/lucyd.ws` (both removed on stop), where clients look for them,
and refuses to start when another lucyd answers on the TCP address.

### WebSocket listener

- Address: `127.0.0.1:7421` by default, changed by `lucyd run --ws-listen` or `LUCYD_WS_LISTEN`;
  clients can read `LUCYD_WS_ADDR` or the `lucyd.ws` file (`lucyd_proto::address::daemon_ws_address`).
  If the WebSocket port is taken (e.g. another workspace's daemon holds 7421), lucyd logs a
  warning and keeps serving TCP only.
- **Command policy**: the TCP transport is `Full`; the WebSocket transport is `Restricted` and
  refuses `shutdown` — a browser must not be able to stop the daemon. Everything else
  (`start`/`stop`/`restart`/`reload`/…) is allowed.
- **Origin check** at the handshake: the `Origin` header must be absent (non-browser clients)
  or point at a loopback host (`localhost`, `127.0.0.1`, `[::1]`), otherwise the handshake is
  rejected with 403. This only stops foreign web pages from driving lucyd through the user's
  browser; it is **not** authentication. Any local process can still use the WebSocket exactly
  like the TCP port.
- **Network exposure warning**: lucyd has no authentication on either transport. If the control
  panel is served on the network (Vite `host: true` and reached through a LAN address), anyone
  who can open the page can start/stop units through the relay. Keep the panel on localhost, or
  front it with the panel's own auth, when the machine is reachable from an untrusted network.

The **UNITS** tab of the control panel (`control_panel/src/Pages/Units.tsx`, route `/units`) uses
this WebSocket: it lists the modules and units with live state badges, shows the detail of the
selected unit (exec, pid, logs, dependencies, timer), and offers start/stop/restart per unit and
a global reload. It reconnects with a growing delay and shows a « lucyd injoignable » banner
while the daemon is unreachable.

## Running it

| Task | Purpose |
|------|---------|
| `pixi run lucyd` | Daemon in the foreground; Ctrl-C stops every unit |
| `pixi run lucy-tui` | Terminal interface |
| `pixi run lucyctl -- start emulator.robot@so_arm101_urdf --wait` | Command line |
| `pixi run lucyd-test` | fmt, clippy and the Rust tests |

`LUCYD_LISTEN` (or `lucyd run --listen`) changes the TCP address, `LUCYD_WS_LISTEN`
(or `lucyd run --ws-listen`) the WebSocket one, `LUCYD_LOG` the log filter.

## Limits of the POC

- A lucyd killed with `SIGKILL` leaves its units running.
- Only `core` (`rsp@`, `rosbridge@`, `config@`, `zenohd@`), the `emulator` and `hardware` backends and the robot modules declare units. `emulator.robot@` starts
  `emulator.urdf@` (URDF and `controllers.yaml` in `%t/%i`), `core.rsp@`, `emulator.control@` (`ros2_control_node` on
  `lucy_emulator_control/EmulatorSystem`, whose joints echo the clamped command) and `emulator.controllers@`.
  The `gazebo` backend declares none yet.
- `hardware.robot@<instance> <robot>` has the same shape as the emulator: `hardware.urdf@`, `core.rsp@`, `hardware.control@` (`ros2_control_node`, `LUCY_SHM_DIR` set) `hardware.controllers@` and `hardware.torque@` (`scripts/torque_gate.py`: Control Robot ON/OFF from `/lucy/active_client` writes 1.0/0.0 on the `torque_enable` controllers, on each change and each time a controller starts listening; off by default), no `lucy_bringup` or supervisor. `hardware.calibrated@` (`lucy_config_generator.require_calibrated`) fails while an enabled actuator has no physical limits, and `hardware.control@` requires it: while waiting for calibration `ros2_control` stays off, and the target stays up with the bridge and `hardware.calibration@` (control and controllers are `wants`). Applying a calibration restarts the robot target, which replays the oneshot. The firmware bridges are units of the robot module, one per board
  (`so_arm101_urdf.bridge_linux_so_arm@`, `inmoov_urdf.bridge_rp2040_*@`), which `bridge_exec.py` resolves (serial from the
  active hardware config) and execs. Start a robot through its own target, always with the robot argument:
  `lucyctl start so_arm101_urdf.robot@so1 so_arm101_urdf`. `inmoov_i2_urdf` declares none yet: under lucyd its stack has no bridge.
- The SHM segment of each ros2_control node is the file `%t/%i/shm/<node>.shm` (`LUCY_SHM_DIR`), not a `/dev/shm` object:
  nodes of one instance never share a segment, and `.lucy/run` is on disk, not tmpfs. Without `LUCY_SHM_DIR` (launcher,
  `lucy_bringup`) the POSIX name `/<node>.domain<ROS_DOMAIN_ID>` is unchanged.
- A restart of `emulator.control@` does not run `emulator.controllers@` again: restart `emulator.robot@` instead.
- The Windows build is compiled and linted, not run yet.
