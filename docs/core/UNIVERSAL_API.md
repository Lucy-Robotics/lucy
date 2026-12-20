# Universal API

`modules/core/api` (`lucy-api`, Rust) is the Universal API, the stack's web gateway to ROS 2
([wp/114](https://projects.lucy-robotics.com/wp/114)). `web_ros_api.launch.py` starts it once `/config/get` exists, on
`127.0.0.1`, port `PORT_API` (9180, plus the instance number), so each instance has its own. The control panel's
Vite server proxies it at `/api`, for instance `ws://<panel>/api/robot/stream`.

With `LUCY_PANEL_DIR` (a built panel), it also serves that panel on `127.0.0.1:PORT_CONTROL_PANEL` (4004) and itself
under `/api`, so an installed Lucy needs no Vite server.

The control panel takes control and streams its joint targets through it.
There are no accounts yet: any client may take control ([wp/603](https://projects.lucy-robotics.com/wp/603)).

| Route | What it does |
|---|---|
| `GET /health` | `ok` |
| `WS /ros` | The roslib JSON protocol on the declared routes: topics, `call_service`, `send_action_goal`, `cancel_action_goal`; `?client_id=` names the client |
| `GET /routes` | The routes the installed modules expose (see Module routes) |
| `GET /robot/joints` | Joint names, in the order of every frame |
| `GET /robot/mesh?path=...&quality=...` | A URDF mesh as raw bytes from `/mesh/get`; `x-lucy-mesh-encoding` is `glb`, `zlib` or `utf8` |
| `WS /robot/stream` | Binary joint targets up, joint states down. Only the latest target counts. |

## Module routes

Each module declares what the API may open to clients in an `[api]` table of its `module.toml`. `gen_modules.py`
checks the tables and copies them into `installer/modules.json`; at startup `lucy_api` keeps the routes of the
modules in `.lucy/installed.json` (the default modules without it), found under `LUCY_ROOT` or `PIXI_PROJECT_ROOT`.

```toml
[[api.topic]]
name = "/lucy/teleop_leader/joints"
type = "sensor_msgs/msg/JointState"
access = "subscribe"          # subscribe, publish or both

[[api.topic]]
name = "/*/commands"          # * matches any run of characters, for names from the hardware YAML
type = "std_msgs/msg/Float64MultiArray"
access = "publish"
control = true                # it moves the robot: only the client in control may publish

[[api.service]]
name = "/lucy/teleop_leader/enable"
type = "std_srvs/srv/SetBool"

[[api.action]]
name = "/configure_pipeline"
type = "lucy_msgs/action/ConfigurePipeline"

[[api.stream]]
kind = "video"                # a transport lucy_api implements: joints, video, webrtc
name = "*"
type = "sensor_msgs/msg/CompressedImage"

[[api.delegate]]
name = "teleop_leader"        # the client in control can hand its targets to this node
targets = "/lucy/teleop_leader/targets"
follow = "/lucy/teleop_leader/follow"
```

Topics, services and actions travel as JSON on `WS /ros`, in the JSON protocol roslib speaks, so ROSLIB works unchanged.
An undeclared topic is refused with a `status` message, and a `control = true` topic takes messages only from the
client in control. A subscription takes the `qos` it asks for, else one that matches every publisher of the topic:
latched only when they all are, a history the sum of theirs, at most 25.
Clients asking for the same topic and QoS share one ROS subscription, converted to JSON once; a latched topic's
last messages, up to that history, go to each client that joins. A client more than 8 MB behind loses its oldest topic
messages; replies always reach it. Image, point cloud and `UInt8MultiArray` `data` (`uint8[]`) travels base64, as roslib
expects it.

Service calls answer `service_response` and goals `action_feedback` then `action_result`, in the shapes roslib expects; a
refused call answers at once with `result: false`. A call waits for its `timeout` (seconds), 120 s by default, and a
goal 10 s to be accepted. `/rosapi/nodes` and `/rosapi/publishers` come from the ROS graph, without the rosapi node.

The panel dials `/api/ros` of its own origin.

A stream is for the hot paths: its kind names the binary transport that carries it, such as `joints` for `WS /robot/stream`.
`WS /stream/video?topic=<name>` serves a declared `video` stream: each binary message is the `CompressedImage` `data`
as is. The client answers each frame with an empty text message: at most 2 frames wait for that answer, so a slow network
skips to the newest frame instead of queueing old ones. An undeclared topic answers 404.

## WebRTC video

The optional `webrtc` addon (`modules/addons/webrtc`, Rust) sends a camera as H.264, which adapts to the network, instead of
whole JPEG images. Without it nothing more is built and the panel keeps `/stream/video`.

1. The panel posts its SDP offer to `POST /stream/webrtc?topic=<name>` and gets the SDP answer. The topic must be declared
   as both a `video` and a `webrtc` stream, else 404; 503 when the addon does not answer within 2 s.
2. `lucy_api` passes the offer to the addon through `/lucy/webrtc/offer` (`lucy_msgs/srv/WebRtcOffer`).
3. The video then goes straight from the addon to the browser over UDP, encrypted, on a port the system picks.

The panel chooses once, when the camera opens: WebRTC, or `/stream/video` if it is refused or not connected within 5 s.
A lost connection reopens by itself. Each viewer has its own encoder, whose bitrate (150 kbit/s to 4 Mbit/s) and picture size
(full, half, quarter) follow the network. After a sharp drop it pauses 0.3 s and restarts from a whole picture, rather than
let late packets freeze the image.

Only the robot's own addresses are offered: it works on a local network or a VPN, not across the Internet (no STUN or TURN).
It has no audio.

## Control

Each WebSocket is a client of `client_registry_node`: the API sends its heartbeat and, when the socket closes, its goodbye.

1. The server's first message names the client: `{"client_id": "lucy_api_1"}`, or the name it gave in `?client_id=`. A name is public and proves nothing: control keeps cooperating clients apart, it does not authenticate them.
   A client that also publishes `control = true` topics on `WS /ros` must give the same name on both sockets.
2. The text message `acquire` (or `release`) goes through `/lucy/control`; the reply is
   `{"active_client": "...", "refused": "<reason, empty when granted>"}`.
   Before asking for control, `lucy_api` sends the measured pose to the controllers so the robot holds still,
   and refuses control while that pose is unknown.
3. Targets reach ROS only from the active client. The others are dropped, as are frames holding NaN or infinity.
4. `delegate <name>` hands the client's targets to a node a module declares in `[[api.delegate]]`, and `undelegate`
   takes them back; the reply is `{"delegate": "<name, empty when refused>", "refused": "..."}`. Only the client in
   control can delegate. `lucy_api` calls the node's `follow` service (`std_srvs/srv/SetBool`) with `true`, then
   forwards each `JointTrajectory` the node publishes on `targets` as that client's target. A release, a lost control
   or a closed socket ends the delegation: the forwarding stops first, then `follow` is called with `false`.

Targets go to every active `JointTrajectoryController` listed by `/controller_manager/list_controllers`, one `JointTrajectory` point each.
A delegated target whose `JointTrajectory` carries a `header.stamp` goes with the three before it, each with the time it was
read, so the robot follows the path the node saw even when a message comes late. A stamp on another clock than
`/joint_states` is ignored.

## Journal

`lucy_api` appends who did what to `<data>/journal/api.jsonl`, where `<data>` is `$LUCY_DATA_DIR`, else `$XDG_DATA_HOME/lucy`,
else `~/.local/share/lucy`. At 5 MB the file becomes `api.jsonl.1`, replacing the older one. One JSON object per line:
`{"at_ms": ..., "client": "lucy_api_1", "address": "192.168.1.20", "action": "delegate", "target": "teleop_leader", "error": ""}`.

| `action` | `target` | When |
|---|---|---|
| `acquire`, `release` | | a client asks for control or gives it back; `error` is the refusal |
| `in_control` | | the client in control changed, whoever asked; an empty `client` means nobody |
| `delegate`, `delegation_ended` | delegation | a delegation is asked for, then ends for any reason |
| `call`, `call_failed` | service | a service call through `/ros`, except `/rosapi/*`; then its failure, if any |
| `goal`, `goal_failed`, `cancel` | action, goal id for `cancel` | the same for an action goal |
| `publish` | topic | a client's first message on a motion topic, then each change between allowed and refused |

Targets and message contents are not recorded. Without accounts, a client is a connection: `address` is what the panel's
proxy reports, `local` for a program that connects to the port directly, and such a program can send a false one.

## Build

colcon builds `lucy_api` with the `ros` feature (r2r), with the cargo that `pixi run rust-setup` installs in the Pixi env (install.py runs it);
a failed build fails the install. On Windows and Linux bindgen loads conda-forge's libclang. `/lucy/socket_count` (latched) counts
the open `/ros` sockets, so the client registry drops a closed tab within 1.5 s. A plain `cargo build` uses a loopback robot
instead, which echoes the active client's targets as joint states.

```bash
cargo test                                                   # loopback, no ROS needed
pixi run bash -c 'source install/setup.bash && cd modules/core/api && cargo test --features ros'
```

## Joint frame

Little endian: `seq u32`, `t_us u64`, `duration_ms u16`, `count u16`, then `count` × `f32` positions.
Six joints take 40 bytes, against about 300 for the same JointTrajectory as JSON on `/ros`.

## Transport benchmark

```bash
cd modules/core/api
cargo run --release --example transport_bench -- ../../robots/so_arm101_urdf
```

Both ends run in Rust on loopback, so the table compares formats only. MacBook, 2026-12-18:

| Path | p50 ms | p99 ms | max ms | KiB per message |
|---|---|---|---|---|
| Joints 100 Hz, binary (lucy-api) | 0.157 | 0.281 | 0.338 | 0.0 |
| Joints 100 Hz, JSON | 0.160 | 0.302 | 0.491 | 0.3 |
| 26 GLB meshes, binary | 0.100 | 0.160 | 0.209 | 39.6 |
| 26 GLB meshes, base64 JSON | 0.175 | 0.387 | 0.627 | 52.9 |
| Camera 60 KB JPEG at 30 fps, binary | 0.206 | 0.336 | 0.461 | 58.6 |
| Camera 60 KB JPEG at 30 fps, base64 JSON | 0.382 | 0.522 | 0.654 | 78.2 |

## Bridge against the Python bridge it replaced

The same JSON messages from a ROS publisher to a WebSocket client, on one Mac M-series, release build, two runs
(`cargo run --release --features ros --example bridge_bench <reference url> <lucy_api url>/ros`, both servers
running on their own ports):

| Topic | Python bridge p50 / p99 | `WS /ros` p50 / p99 |
|---|---|---|
| JointState, 6 joints, 100 Hz | 0.55 / 0.84 ms (one run) | 0.21 to 0.29 / 0.34 to 0.73 ms |
| CompressedImage, 60 KB, 30 Hz | 2.37 / 2.79 to 5.49 ms | 0.59 to 0.61 / 0.74 to 0.76 ms |

The bridge halves the joint state latency and cuts the image latency by four, with a much shorter tail. Both still
send JSON: the `joints` and `video` streams stay the hot paths.

The same 60 KB JPEG at 30 Hz through lucy_api's two paths, release build, two runs
(`cargo run --release --features ros --example video_bench`, MacBook, 2026-12-18):

| Path | p50 ms | p99 ms | Bytes per frame |
|---|---|---|---|
| `WS /ros`, base64 JSON | 0.50 | 0.65 to 0.68 | 80 128 |
| `WS /stream/video`, binary | 0.22 to 0.23 | 0.35 to 0.81 | 60 000 |

A browser also skips the base64 decode the viewer ran on every frame.

## Transport per data kind

| Data | Transport | Why |
|---|---|---|
| Joint targets and states | Binary WebSocket, latest only | Works in every browser. Small frames, no JSON on the hot path. |
| Leader to follower teleop | None, it stays in ROS | The API only authorizes the leader. |
| GLB meshes | HTTP `GET`, binary | Already meshopt compressed. Base64 adds a third and doubles the time. |
| Camera | WebRTC | Most of the latency is the camera and USB. Binary WebSocket JPEG is the simple fallback. |
| Later | WebTransport datagrams | No head-of-line blocking on a lossy Wi-Fi. Safari since 26.4, IETF draft. |

## WebRTC or WebSocket

`modules/addons/webrtc/ros/examples/compare` shows the same 720p camera at 30 images/s in Chromium over a simulated network
(`tc netem`), the image number read back from the screen. Median of 3 runs on a Linux server, 2026-12-18:

| Network (one-way delay, loss, rate) | Video | Delay p50 / p95 ms | Images/s | Frozen | Mbit/s |
|---|---|---|---|---|---|
| Wired (1 ms, 0 %, 1 Gbit/s) | WebSocket | 14 / 22 | 30.0 | 0 % | 29.1 |
| | WebRTC | 41 / 56 | 29.8 | 0 % | 4.2 |
| Busy Wi-Fi (5 ms, 1 %, 30 Mbit/s) | WebSocket | 133 / 221 | 16.9 | 0 % | 16.0 |
| | WebRTC | 47 / 63 | 29.4 | 0 % | 4.1 |
| Internet (40 ms, 1 %, 10 Mbit/s) | WebSocket | 818 / 1358 | 2.3 | 88 % | 2.3 |
| | WebRTC | 98 / 179 | 25.7 | 0 % | 4.2 |
| Weak 4G (80 ms, 3 %, 5 Mbit/s) | WebSocket | 2826 / 4171 | 0.7 | 100 % | 0.7 |
| | WebRTC | 210 / 366 | 19.6 | 6.9 % | 2.3 |
| Walking away (30 down to 1 Mbit/s, then back) | WebSocket | 129 / 739 | 9.0 | 43 % | 9.8 |
| | WebRTC | 55 / 145 | 26.8 | 3.0 % | 2.3 |

Switching between the two while watching was measured too and dropped: it went back and forth every 2 to 15 s on a limited
network, and froze 19 % of the time when walking away, against 3 % for WebRTC alone. WebRTC costs about 40 % of one server
core per viewer; the WebSocket costs about 1 %.
