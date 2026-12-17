# Universal API

`modules/core/api` (`lucy-api`, Rust) is the first step of the Universal API that replaces rosbridge
([wp/114](https://projects.lucy-robotics.com/wp/114)). It listens on `127.0.0.1:${LUCY_API_PORT:-9180}`.
There are no accounts yet: every client has every right ([wp/603](https://projects.lucy-robotics.com/wp/603)).

| Route | What it does |
|---|---|
| `GET /health` | `ok` |
| `WS /robot/stream` | Binary joint targets up, joint states down. Only the latest target counts. |

Until the ROS link lands, a loopback robot sends each target back as the joint state.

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
| GLB meshes | HTTP `GET`, binary, cached | Already meshopt compressed. Base64 adds a third and doubles the time. |
| Camera | WebRTC | Most of the latency is the camera and USB. Binary WebSocket JPEG is the simple fallback. |
| Later | WebTransport datagrams | No head-of-line blocking on a lossy Wi-Fi. Safari since 26.4, IETF draft. |
