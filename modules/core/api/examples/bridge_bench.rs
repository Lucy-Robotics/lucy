use std::time::{Duration, SystemTime, UNIX_EPOCH};

use futures_util::{SinkExt, StreamExt};
use r2r::builtin_interfaces::msg::Time;
use r2r::sensor_msgs::msg::{CompressedImage, JointState};
use r2r::std_msgs::msg::Header;
use r2r::{Node, QosProfile};
use serde_json::{Value, json};
use tokio_tungstenite::tungstenite::Message;

const SAMPLES: usize = 300;
const WARM_UP: usize = 20;
const IMAGE_BYTES: usize = 60_000;

fn now_us() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_micros() as u64
}

fn stamp() -> Header {
    let us = now_us();
    Header {
        stamp: Time {
            sec: (us / 1_000_000) as i32,
            nanosec: ((us % 1_000_000) * 1_000) as u32,
        },
        frame_id: String::new(),
    }
}

fn spawn_publishers() {
    let mut node = Node::create(r2r::Context::create().unwrap(), "bridge_bench", "").unwrap();
    let joints = node
        .create_publisher::<JointState>("/bench/joints", QosProfile::default())
        .unwrap();
    let image = node
        .create_publisher::<CompressedImage>("/bench/image", QosProfile::default())
        .unwrap();
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_millis(10));
        loop {
            tick.tick().await;
            let state = JointState {
                header: stamp(),
                name: (1..=6).map(|i| format!("joint_{i}")).collect(),
                position: vec![0.1, -0.2, 0.3, -0.4, 0.5, -0.6],
                ..Default::default()
            };
            let _ = joints.publish(&state);
        }
    });
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_micros(33_333));
        let data: Vec<u8> = (0..IMAGE_BYTES).map(|i| (i % 251) as u8).collect();
        loop {
            tick.tick().await;
            let frame = CompressedImage {
                header: stamp(),
                format: "jpeg".into(),
                data: data.clone(),
            };
            let _ = image.publish(&frame);
        }
    });
    std::thread::spawn(move || {
        loop {
            node.spin_once(Duration::from_millis(1));
        }
    });
}

struct Sample {
    latency_us: u64,
    bytes: usize,
}

async fn measure(url: &str, topic: &str, msg_type: &str) -> Vec<Sample> {
    let (mut socket, _) = tokio_tungstenite::connect_async(url).await.unwrap();
    let subscribe = json!({"op": "subscribe", "id": "bench", "topic": topic, "type": msg_type});
    socket
        .send(Message::Text(subscribe.to_string().into()))
        .await
        .unwrap();
    let mut samples = Vec::new();
    while samples.len() < SAMPLES + WARM_UP {
        let Some(Ok(Message::Text(text))) = socket.next().await else {
            continue;
        };
        let arrived = now_us();
        let message: Value = serde_json::from_str(&text).unwrap();
        let Some(stamp) = message.pointer("/msg/header/stamp") else {
            continue;
        };
        let sent =
            stamp["sec"].as_u64().unwrap() * 1_000_000 + stamp["nanosec"].as_u64().unwrap() / 1_000;
        samples.push(Sample {
            latency_us: arrived.saturating_sub(sent),
            bytes: text.len(),
        });
    }
    samples.split_off(WARM_UP)
}

fn report(server: &str, what: &str, mut samples: Vec<Sample>) {
    samples.sort_by_key(|s| s.latency_us);
    let at = |q: f64| samples[((samples.len() - 1) as f64 * q) as usize].latency_us as f64 / 1000.0;
    let bytes = samples.iter().map(|s| s.bytes).sum::<usize>() / samples.len();
    println!(
        "{what:<26} {server:<10} p50 {:>6.2} ms  p99 {:>6.2} ms  {:>7} B",
        at(0.5),
        at(0.99),
        bytes
    );
}

#[tokio::main]
async fn main() {
    let args: Vec<String> = std::env::args().collect();
    let servers = [
        ("reference", args[1].clone()),
        ("lucy_api", args[2].clone()),
    ];
    spawn_publishers();
    tokio::time::sleep(Duration::from_secs(2)).await;
    for (what, topic, msg_type) in [
        (
            "JointState 6 joints 100 Hz",
            "/bench/joints",
            "sensor_msgs/msg/JointState",
        ),
        (
            "Image 60 KB 30 Hz",
            "/bench/image",
            "sensor_msgs/msg/CompressedImage",
        ),
    ] {
        for (server, url) in &servers {
            report(server, what, measure(url, topic, msg_type).await);
        }
    }
    std::process::exit(0);
}
