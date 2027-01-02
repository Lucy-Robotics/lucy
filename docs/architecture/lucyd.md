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
    panel[control panel]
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
| `wanted_by` | Targets that `wants` this unit, declared by the unit itself: `<target>` or `<target>@%i`, `?` skips a missing one |
| `after`, `before` | Start order only, between units of the same job; in a `target`, `requires` and `wants` imply `after` |
| `env`, `cwd` | Environment added to lucyd's own, working directory (default `%m`); a unit of a robot already gets its zenoh router, `LUCY_INSTANCE` and `LUCY_ARG1`, `LUCY_ARG2`, ... . The `env` of a target goes to every unit of its instance. It cannot change while a target of the instance runs or one of its units stops, and such an instance is left stopped after a crash of lucyd |
| `args`, `instance` | Templates only, the arguments of the instance and which of them name it, see [Arguments](#arguments) |
| `restart`, `restart_sec` | `no`, `on-failure` or `always`; delay in seconds (default 1) |
| `relaunch` | `false` on a template: after a lucyd crash the instance's leftovers are killed but it is not started again (default `true`). Starting such a unit, directly or as a dependency, bans the relaunch until the whole instance is stopped, even if that unit stops first. `hardware.robot@`, `hardware.stack@`, `hardware.control@`, `lucy.hardware@` and the `robot@` of each robot set it: a robot may move |
| `restart_on` | Module types (`["addon"]`) the unit reads at startup: a `reload` restarts it when a module of that type was installed or removed |
| `resources` | `tcp_ports = 1` allocates one port per unit and instance (`%p`; more than 1 is refused), kept until the whole instance is stopped, unless another program took it while the unit was down; `exclusive = [...]` values two instances may not share |
| `stop_timeout` | Seconds between the terminate signal and the kill (default 10) |
| `ready` | `{ tcp = <port> }` or `{ exec = [...] }`, plus `timeout` (default 30 s): the service stays `activating` until the probe passes. A service that exits 5 times in a row before that is `failed`, whatever its `restart` |
| `description` | Shown by the clients |
| `tags` | Labels clients group units by (`["robot"]`, `["tools"]`); an instance has its template's. `lucy-tui` lists `robot` units under Backend on its Launch page, the control panel under Control Interfaces and the others under Tools |
| `slots` | Values at most one running unit per instance may hold, hidden from the clients: each backend's `stack@` holds `backend`, so a backend started directly is refused beside another one |
| `unit`, `on_active_sec`, `on_unit_active_sec`, `on_unit_inactive_sec` | Timers only, see below |

A tag declared `exclusive` at the top of a `module.toml` allows at most one running unit with
that tag per instance: lucyd refuses to start `lucy.hardware@arm` until `lucy.emulator@arm` and every
process it started are down (a robot runs on one backend at a time). Any module may declare it.

```toml
[tags.robot]
exclusive = true
```

`wanted_by` is how a module joins a target without being named by it: installing the module is
enough. An addon that starts with a robot declares `wanted_by = ["core.addons@%i"]`, the target the
`lucy.*@` robot targets want.

A name ending in `@` is a **template**. Starting `core.rsp@so_arm101_urdf` instantiates it with
`%i = so_arm101_urdf`, and `%i` carries over into its dependencies. An instance name holds
letters, digits and `_ - . +`.

| Specifier | Value |
|-----------|-------|
| `%i` | Instance (templates only) |
| `%1` to `%9` | Arguments of the instance, in order (templates only); `%1` is `%i` when the instance has none |
| `%n` | Full unit name |
| `%m` | Module folder |
| `%w` | Workspace root |
| `%t` | Runtime folder, `.lucy/run` |
| `%%` | A literal `%` |

### Arguments

A template declares what it takes as an ordered list: the first entry is `%1`, the second `%2`,
up to `%9`. The simulation takes two:

```toml
[units."simulation@"]
instance = "%1"

[[units."simulation@".args]]
name = "robot"
kind = "module"
module_type = "robot"
module_files = ["gazebo/physics.xacro", "gazebo/gazebo.yaml"]

[[units."simulation@".args]]
name = "world"
kind = "file"
dir = "%w/modules/backends/gazebo/worlds"
extension = "sdf"
default = "default"
```

| Key | Meaning |
|-----|---------|
| `name` | Shown by the clients and the error messages |
| `kind` | `module`: the id of an installed module of type `module_type`. `catalog-module`: ids of `installer/modules.json`, joined by `+`, with a `-` before one to remove. `file`: the name, without `.<extension>`, of a file of `dir` |
| `module_files` | Files a `module` must hold: the start of another one is refused, and the panel greys it out |
| `default` | Value when the start gives none |

`instance` tells which arguments name the instance. It is optional with one argument (`%1`) and
required from two: `"%1"` runs one simulation per robot, `"%1+%2"` one per pair.

| Start | `%1` | `%2` | `%i` |
|-------|------|------|------|
| `lucy.simulation@so_arm101_urdf` | `so_arm101_urdf` | `default` | `so_arm101_urdf` |
| `lucy.simulation@so_arm101_urdf:cube` | `so_arm101_urdf` | `cube` | `so_arm101_urdf` |
| `lucy.simulation@ --arg so_arm101_urdf --arg cube` | `so_arm101_urdf` | `cube` | `so_arm101_urdf` |
| `lucy.simulation@left --arg so_arm101_urdf --arg cube` | `so_arm101_urdf` | `cube` | `left` |

`:` only separates arguments in a start and is never part of a unit name: `stop` and `restart`
take the name of the unit, `lucy.simulation@so_arm101_urdf`.

- The arguments belong to the instance: every unit `@<instance>` expands the same ones, declared
  or not. An addon started on a running instance (`ros_gui.rviz@left`) takes them over.
- Each argument is the one given, else the one the instance already has, else its `default`; a
  start with one missing is refused.
- While an instance runs, an argument it has cannot change; one it does not have yet can be added.
- A template that declares nothing (`core.rsp@`) accepts one argument, unchecked.
- In `requires`, `wants`, `after`, `before` and `unit`, an argument may only appear in
  `<...>@%i`, as in `%1.robot@%i`: two instances never share a unit.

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

`lucyd check` (`pixi run lucyd-check`, and `lucy` at each start or change of a module) validates every manifest: unknown keys and references,
bad specifiers and arguments, dependency or ordering cycles.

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
  Activating --> Failed: 5th exit before ready
  Failed --> Inactive: stop
```

Jobs (a start waiting for its dependencies) are kept apart from the unit states, in the scheduler.
The daemon itself only has `loading`, `running` and `shutting down`.

On Unix every service runs in its own process group: stop sends `SIGTERM` to the group, then
`SIGKILL` after `stop_timeout`. On Windows each service gets a Job Object: stop sends
`CTRL_BREAK`, then the whole job is terminated once the service exits or `stop_timeout` elapses.
A bare program name such as `yarn` is looked up with `PATHEXT` there, so `yarn.cmd` runs.
Output goes to `.lucy/run/logs/<unit>.log`; `get` returns the last lines. The logs that ROS writes go to
`.lucy/run/logs/ros`, unless `ROS_LOG_DIR` is set; lucyd removes those older than 7 days when it starts.

A shutdown has a deadline, the longest `stop_timeout` of the loaded units plus 5 s. Past it, lucyd
logs the units still up, stops them whatever their ordering (a cycle would otherwise wait forever)
and kills the remaining processes.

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
| `start {unit, args}` | `started {unit}` once the job is queued: the unit it runs, whose instance lucyd names when `unit` is a bare template (`lucy.emulator@`) or holds the arguments (`lucy.emulator@<arg>:<arg>`, then without `args`) |
| `stop`, `restart {unit}` | Done once the job is queued, not once it has finished (nor does `start` wait): clients poll `list` until the unit is `active` with no job. `restart` of a target relaunches its running dependents and the members nothing outside needs: running members are restarted, oneshots are replayed (so generated config is rebuilt), and failed members, including those a failed dependency took down, are started again. A member left `inactive` (stopped, or exited cleanly) stays down, unless it is a oneshot. A stopped instance must be started again with its arguments |
| `reload` | Reread the manifests, the installed modules and the Pixi environment, which the units started from then on get. Running units keep their process, except those of a removed module or robot, which stop, and those whose `restart_on` matches, which restart. Units that newly join a running target start. Those of a module of the user wait for the next start of an instance with `relaunch = false`: a program just written could move the robot. A module of the user that lucyd cannot read is left out, with a warning: its units stop, except those of a robot. `lucy add` and `lucy remove` send it |
| `subscribe` | Done; then `state`, `reloaded` and `shutting_down` events on the same connection |
| `shutdown` | Done once every unit has stopped |

The protocol is version 2: clients refuse a daemon that speaks another one. Stop a lucyd that is
already running before updating.

A template of `list` carries its `args`, each with `name`, `module_type`, `refused` (the modules without the `module_files`), `choices` (the files lucyd
found, for a `file`) and `default`. `instances` gives the `args` of each running instance.

Events only carry changes: a client subscribes, then lists.
The daemon writes its TCP address to `.lucy/run/lucyd.addr` and its WebSocket address to
`.lucy/run/lucyd.ws` (both removed on stop), where clients look for them,
and refuses to start when another lucyd answers on the TCP address.

Only one lucyd runs per workspace: it holds a system lock on `.lucy/run/lucyd.lock` until it exits,
and a second one refuses to start, even when the first no longer answers. The system releases the
lock when lucyd dies, so the file stays there and never needs to be deleted. On a disk without file
locks, lucyd logs a warning and starts without this protection.

lucyd records the running instances in `.lucy/run/instances.json`, which it reads after a crash. When
that file is not valid, lucyd renames it to `instances.json.invalid` (replacing an older one), logs an
error and relaunches nothing: units of the previous lucyd may still be running. When it cannot read or
rename the file, it refuses to start. When it cannot write it, it logs the first failure of a series.

### WebSocket listener

- Address: `127.0.0.1:7421` by default, changed by `lucyd run --ws-listen` or `LUCYD_WS_LISTEN`;
  clients can read `LUCYD_WS_ADDR` or the `lucyd.ws` file (`lucyd_proto::address::daemon_ws_address`).
  If the WebSocket port is taken (e.g. another workspace's daemon holds 7421), lucyd logs a
  warning and keeps serving TCP only.
- **Command policy**: both transports are `Full`. *Stop Lucy* in the control panel sends `shutdown`,
  which also closes lucy-tui.
- **Origin check** at the handshake: the `Origin` header must be present and point at a
  loopback host (`localhost`, `127.0.0.1`, `[::1]`), otherwise the handshake is rejected with
  403. Native clients (`lucyctl`, `lucy-tui`, the config pipeline, `tools/lucy_mcp`) use the TCP
  port, so only browsers use the WebSocket. This only stops foreign web pages from driving lucyd
  through the user's browser; it is **not** authentication. A local process can still forge a
  loopback `Origin`, or use the TCP port.
- **Network exposure warning**: lucyd has no authentication on either transport. The control
  panel's dev and preview servers listen on the LAN (Vite `host: true`), so their `/lucyd` relay refuses
  requests that are not local (403 for HTTP, destroyed socket for an upgrade): open the panel on
  `localhost` to use it. There is no opt-out; a LAN browser would be refused by lucyd's Origin
  check anyway. A phone still controls the robot already running: `^/api/` follows the API port of
  the first instance in `.lucy/run/instances.json`. It cannot start or stop one. A reverse proxy on the same host connects from loopback: the relay refuses it when
  it sends the public `Host` or a forwarding header (`X-Forwarded-For`, `X-Real-IP`, `Forwarded`, `Via`).
  nginx's bare `proxy_pass` sends neither and looks local, so block `/lucyd` in the proxy, or route it as in
  [Public website](#public-website). Known gap: `^/api/` and
  `^/api-port/*` (lucy_api) are still reachable from the LAN with no loopback guard.

### Public website

`LUCYD_PUBLIC_LISTEN=127.0.0.1:7422` (or `lucyd run --public-listen`) opens a second WebSocket, off by
default, whose visitors can list the robots and switch the emulated one (`start` and `stop` of
`lucy.emulator@`). Everything else is refused: the real robot, Gazebo, `lucy.change@`, `reload`. The rights
come from the port, not from a header a visitor could forge, so any `Origin` is accepted there.

Route `/lucyd` of the site to that port, never to the panel or to 7421. With Caddy:

```
demo.lucy-robotics.com {
    handle /lucyd* {
        reverse_proxy 127.0.0.1:7422
    }
    handle {
        reverse_proxy 127.0.0.1:4004
    }
}
```

Every visitor shares the same robot. `^/api/` is not filtered: never plug a real robot into this machine.

The control panel talks to this WebSocket through `control_panel/src/Services/lucyd/` (transport,
client, store); the client reconnects with a growing delay while the daemon is unreachable.

## Running it

| Task | Purpose |
|------|---------|
| `pixi run lucyd` | Daemon in the foreground; Ctrl-C or closing the terminal stops every unit, unless it runs with `nohup` |
| `pixi run lucy-tui` | Terminal interface |
| `pixi run lucyctl -- start emulator.robot@so_arm101_urdf --wait` | Command line |
| `eval "$(pixi run lucyctl -- env)"` | In any shell: the ROS tools see the running robot (`env so1` when several run) |
| `pixi run lucyd-test` | fmt, clippy and the Rust tests |

`LUCYD_LISTEN` (or `lucyd run --listen`) changes the TCP address, `LUCYD_WS_LISTEN`
(or `lucyd run --ws-listen`) the WebSocket one, `LUCYD_LOG` the log filter.

Each robot has its own zenoh router, listening on localhost only, so two robots can use the same
topic names without mixing. lucyd points every unit of a robot at that router, so a `module.toml`
does not name it. `pixi run shell`, `pixi run rqt` and `pixi run lucy-cli` connect to the running
robot by themselves when they start; open them again after switching robots. With `lucyctl env`, run
`ros2 daemon stop` too: the ros2 daemon keeps the RMW it was started with.

## Limits of the POC

- A lucyd killed with `SIGKILL` leaves its units running.
- Only `core` (`rsp@`, `api@`, `config@`, `zenohd@`), the `emulator`, `hardware`, `gazebo`, `mujoco` and `emulated_hardware` backends and the robot modules declare units. `emulator.robot@` starts
  the infra (`core.zenohd@`, `core.api@`, `core.config@`) and `emulator.stack@`: `emulator.urdf@` (URDF, `controllers.yaml` and the `source.yaml` they come from in `%t/%i`), `core.rsp@`, `emulator.control@` (`ros2_control_node` on
  `lucy_emulator_control/EmulatorSystem`, whose joints echo the clamped command) and `emulator.controllers@`.
  Each backend splits its `robot@` this way: a config pipeline reload restarts `<backend>.stack@` only, so the infra, and the
  action server running the reload, stay up.
- `gazebo.robot@<robot>:<world>` has the same shape. Its `gazebo.stack@` holds `gazebo.urdf@` (simulated URDF, `controllers.yaml`,
  bridge and cameras in `%t/%i`), `core.rsp@`, `gazebo.world@` (a copy of `worlds/<world>.sdf` with the robot's `gazebo/gazebo.yaml`),
  `gazebo.sim@` (`gz sim`, server only), `gazebo.spawn@`, `gazebo.controllers@`, `gazebo.bridge@` (`/clock`, cameras, sensors) and
  `gazebo.cameras@` (JPEG topics). Gazebo hosts the controller manager, so there is no `control@`, and its joints have no torque
  to enable. `gazebo.sim@` is not restarted alone after a crash, since the new world would lack the robot: restart `gazebo.stack@`.
  `gazebo.window@` (`gz sim -g`), also in the stack, shows the window, unless `.lucy/headless` exists (Headless in `lucy-tui`) or there is no screen.
- `mujoco.robot@` runs the control chain of the hardware backend, with `mujoco.sim@` in place of the firmware bridges and no calibration.
  `mujoco.sim@` opens a window, unless `.lucy/headless` exists or there is no screen.
- `emulated_hardware.robot@` runs `hardware.robot@` and the bridges of the robot unchanged. Its `env` gives them the USB port of
  `emulated_hardware.servos@` in place of the real ones, and a calibration folder of their own.
- `hardware.robot@<instance> <robot>` has the same shape as the emulator, its `hardware.stack@` holding `hardware.urdf@`, `core.rsp@`, `hardware.control@` (`ros2_control_node`, `LUCY_SHM_DIR` set) `hardware.controllers@` and `hardware.torque@` (`modules/drivers/control_chain/scripts/torque_gate.py`: Control Robot ON/OFF from `/lucy/active_client` writes 1.0/0.0 on the `torque_enable` controllers when a `/lucy/active_client` message (republished at 1 Hz) turns it ON or OFF and each time a controller starts listening; off by default. A lock already held when the gate starts, as after a stack restart, needs a fresh OFF then ON, with one warning. A respawn of the gate alone (on-failure, or `lucyctl restart hardware.torque@<instance>`) while control is held therefore writes 0.0: the arm goes limp until OFF then ON, which fails safe. `hardware.torque@` is ordered only after `core.config@`, which it does not require: a stack started on its own has no lock and stays OFF), no `lucy_bringup` or supervisor. `hardware.calibrated@` (`lucy_hardware.require_calibrated`, on the `source.yaml` of `%t/%i`) fails while an enabled actuator has no physical limits, and `hardware.control@` requires it: while waiting for calibration `ros2_control` stays off, and `hardware.stack@` stays up because control and controllers are `wants`, while the bridge (in `<robot>.robot@`) and `hardware.calibration@` (in `hardware.robot@`) stay outside the stack. Applying a calibration restarts `hardware.stack@`: the oneshot is replayed and now passes, and `hardware.control@` and `hardware.controllers@`, failed until then, are started again. The firmware bridges are units of the robot module, one per board
  (`so_arm101_urdf.bridge_linux_so_arm@`, `inmoov_urdf.bridge_rp2040_*@`, `inmoov_i2_urdf.bridge_rp2040_*@`), which `bridge_exec.py` resolves (serial from the
  `source.yaml` that `hardware.urdf@` wrote in `%t/%i`) and execs, unless an actuator model has no installed driver. Start a robot through its own target, always with the robot argument:
  `lucyctl start so_arm101_urdf.robot@so1 --arg so_arm101_urdf`.
- Each backend generates its own files: `python -m lucy_<backend>.stack <robot folder> <run folder> [--config <yaml>]` renders the active configuration, or the
  given one, and replaces the files of the run folder only once all of them are written. An error is one message on stderr and exit code 1.
  `hardware.urdf@` also refuses generated limits that do not match the calibration.
- The SHM segment of each ros2_control node is the file `%t/%i/shm/<node>.shm` (`LUCY_SHM_DIR`), not a `/dev/shm` object:
  nodes of one instance never share a segment, and `.lucy/run` is on disk, not tmpfs. Without `LUCY_SHM_DIR` (launcher,
  `lucy_bringup`) the POSIX name `/<node>.domain<ROS_DOMAIN_ID>` is unchanged.
- A restart of `emulator.control@` does not run `emulator.controllers@` again: restart `emulator.stack@` instead.
- Windows runs the `emulator` and `hardware` backends, not `gazebo`. CI only covers the emulator: `.github/scripts/ci_lucyd_smoke.py` starts
  `lucy.emulator@so_arm101_urdf` in the full E2E and checks that `shutdown` leaves no process.
  After a crash, the instances are relaunched only within the same Windows logon session.
