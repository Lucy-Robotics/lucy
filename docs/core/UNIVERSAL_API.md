# Universal API

`modules/core/api` (`lucy-api`, Rust) is the first step of the Universal API that replaces rosbridge
([wp/114](https://projects.lucy-robotics.com/wp/114)). `web_ros_api.launch.py` starts it beside rosbridge on
`127.0.0.1`, port `LUCY_API_PORT`, else `PORT_ROSBRIDGE + 90` (9180), so each instance has its own. The control panel's
Vite server proxies it at `/api`, for instance `ws://<panel>/api/robot/stream`.

When the API answers, the control panel takes control and streams its joint targets through it; otherwise it falls
back to rosbridge as before.
There are no accounts yet: any client may take control ([wp/603](https://projects.lucy-robotics.com/wp/603)).

| Route | What it does |
|---|---|
| `GET /health` | `ok` |
| `GET /robot/joints` | Joint names, in the order of every frame |
| `GET /robot/mesh?path=...&quality=...` | A URDF mesh as raw bytes from `/mesh/get`; `x-lucy-mesh-encoding` is `glb`, `zlib` or `utf8` |
| `WS /robot/stream` | Binary joint targets up, joint states down. Only the latest target counts. |

## Control

Each WebSocket is a client of `client_registry_node`: the API sends its heartbeat and, when the socket closes, its goodbye.

1. The server's first message names the client: `{"client_id": "lucy_api_1"}`.
2. The text message `acquire` (or `release`) goes through `/lucy/control`; the reply is
   `{"active_client": "...", "refused": "<reason, empty when granted>"}`.
3. Targets reach ROS only from the active client. The others are dropped, as are frames holding NaN or infinity.

Targets go to every active `JointTrajectoryController` listed by `/controller_manager/list_controllers`, one `JointTrajectory` point each.

## Build

colcon builds `lucy_api` with the `ros` feature (r2r), except on Windows for now. A plain `cargo build` uses a loopback robot
instead, which echoes the active client's targets as joint states.

```bash
cargo test                                                   # loopback, no ROS needed
pixi run bash -c 'source install/setup.bash && cd modules/core/api && cargo test --features ros'
```

## Joint frame

Little endian: `seq u32`, `t_us u64`, `duration_ms u16`, `count u16`, then `count` × `f32` positions.
Six joints take 40 bytes, against about 300 for the same JointTrajectory through rosbridge.

## Transport benchmark

```bash
cd modules/core/api
cargo run --release --example transport_bench -- ../../robots/so_arm101_urdf
```

Both ends run in Rust on loopback, so the table compares formats only. The 6 to 8 ms seen today come from
rosbridge's Python and from the browser, which this benchmark leaves out. MacBook, 2026-12-18:

| Path | p50 ms | p99 ms | max ms | KiB per message |
|---|---|---|---|---|
| Joints 100 Hz, binary (lucy-api) | 0.157 | 0.281 | 0.338 | 0.0 |
| Joints 100 Hz, rosbridge JSON | 0.160 | 0.302 | 0.491 | 0.3 |
| 26 GLB meshes, binary | 0.100 | 0.160 | 0.209 | 39.6 |
| 26 GLB meshes, base64 JSON | 0.175 | 0.387 | 0.627 | 52.9 |
| Camera 60 KB JPEG at 30 fps, binary | 0.206 | 0.336 | 0.461 | 58.6 |
| Camera 60 KB JPEG at 30 fps, base64 JSON | 0.382 | 0.522 | 0.654 | 78.2 |

## Transport per data kind

| Data | Transport | Why |
|---|---|---|
| Joint targets and states | Binary WebSocket, latest only | Works in every browser. Small frames, no JSON on the hot path. |
| Leader to follower teleop | None, it stays in ROS | The API only authorizes the leader. |
| GLB meshes | HTTP `GET`, binary | Already meshopt compressed. Base64 adds a third and doubles the time. |
| Camera | WebRTC | Most of the latency is the camera and USB. Binary WebSocket JPEG is the simple fallback. |
| Later | WebTransport datagrams | No head-of-line blocking on a lossy Wi-Fi. Safari since 26.4, IETF draft. |
