use std::sync::Arc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use futures_util::{SinkExt, StreamExt};
use lucy_api::bridge::BridgeState;
use lucy_api::ros_node::NodeHandle;
use lucy_api::routes::RouteTable;
use r2r::sensor_msgs::msg::CompressedImage;
use r2r::{Node, QosProfile};
use serde_json::{Value, json};
use tokio_tungstenite::tungstenite::Message;

const SAMPLES: usize = 300;
const WARM_UP: usize = 20;
const IMAGE_BYTES: usize = 60_000;
const TOPIC: &str = "/bench/image";

fn now_us() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_micros() as u64
}

fn sent_us(data: &[u8]) -> u64 {
    u64::from_le_bytes(data[..8].try_into().unwrap())
}

fn spawn_camera() -> NodeHandle {
    let mut node = Node::create(r2r::Context::create().unwrap(), "video_bench", "").unwrap();
    let image = node
        .create_publisher::<CompressedImage>(TOPIC, QosProfile::default())
        .unwrap();
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_micros(33_333));
        let mut data: Vec<u8> = (0..IMAGE_BYTES).map(|i| (i % 251) as u8).collect();
        loop {
            tick.tick().await;
            data[..8].copy_from_slice(&now_us().to_le_bytes());
            let _ = image.publish(&CompressedImage {
                format: "jpeg".into(),
                data: data.clone(),
                ..Default::default()
            });
        }
    });
    NodeHandle::spin(node)
}

async fn spawn_api() -> String {
    let routes: RouteTable = serde_json::from_value(json!({
        "topic": [{"name": TOPIC, "type": "sensor_msgs/msg/CompressedImage", "access": "subscribe"}],
        "stream": [{"kind": "video", "name": TOPIC, "type": "sensor_msgs/msg/CompressedImage"}]
    }))
    .unwrap();
    let routes = Arc::new(routes);
    let ros = lucy_api::ros_link::start().unwrap();
    let video = lucy_api::video::router(ros.node.clone(), routes.clone());
    let bridge = BridgeState::new(ros.node, routes, ros.link);
    let app = lucy_api::bridge::router(bridge).merge(video);
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(async move { axum::serve(listener, app).await.unwrap() });
    format!("ws://{address}")
}

struct Sample {
    latency_us: u64,
    bytes: usize,
}

async fn measure_json(base: &str) -> Vec<Sample> {
    let (mut socket, _) = tokio_tungstenite::connect_async(format!("{base}/ros"))
        .await
        .unwrap();
    let subscribe = json!({"op": "subscribe", "id": "bench", "topic": TOPIC,
                           "type": "sensor_msgs/msg/CompressedImage"});
    socket
        .send(Message::Text(subscribe.to_string().into()))
        .await
        .unwrap();
    let mut samples = Vec::new();
    while samples.len() < SAMPLES + WARM_UP {
        let Some(Ok(Message::Text(text))) = socket.next().await else {
            continue;
        };
        let message: Value = serde_json::from_str(&text).unwrap();
        let Some(data) = message.pointer("/msg/data").and_then(Value::as_str) else {
            continue;
        };
        let data = STANDARD.decode(data).unwrap();
        samples.push(Sample {
            latency_us: now_us().saturating_sub(sent_us(&data)),
            bytes: text.len(),
        });
    }
    samples.split_off(WARM_UP)
}

async fn measure_binary(base: &str) -> Vec<Sample> {
    let url = format!("{base}/stream/video?topic={TOPIC}");
    let (mut socket, _) = tokio_tungstenite::connect_async(url).await.unwrap();
    let mut samples = Vec::new();
    while samples.len() < SAMPLES + WARM_UP {
        let Some(Ok(Message::Binary(data))) = socket.next().await else {
            continue;
        };
        socket.send(Message::Text("".into())).await.unwrap();
        samples.push(Sample {
            latency_us: now_us().saturating_sub(sent_us(&data)),
            bytes: data.len(),
        });
    }
    samples.split_off(WARM_UP)
}

fn report(path: &str, mut samples: Vec<Sample>) {
    samples.sort_by_key(|s| s.latency_us);
    let at = |q: f64| samples[((samples.len() - 1) as f64 * q) as usize].latency_us as f64 / 1000.0;
    let bytes = samples.iter().map(|s| s.bytes).sum::<usize>() / samples.len();
    println!(
        "{path:<34} p50 {:>6.2} ms  p99 {:>6.2} ms  max {:>6.2} ms  {:>7} B",
        at(0.5),
        at(0.99),
        at(1.0),
        bytes
    );
}

#[tokio::main]
async fn main() {
    let _camera = spawn_camera();
    let base = spawn_api().await;
    tokio::time::sleep(Duration::from_secs(2)).await;
    report("WS /ros, base64 JSON", measure_json(&base).await);
    report("WS /stream/video, binary", measure_binary(&base).await);
    std::process::exit(0);
}
