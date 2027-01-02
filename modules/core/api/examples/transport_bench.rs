use std::time::{Duration, Instant};

use base64::Engine;
use base64::engine::general_purpose::STANDARD as B64;
use futures_util::{SinkExt, StreamExt};
use lucy_api::frame::JointFrame;
use serde_json::{Value, json};
use tokio::net::TcpListener;
use tokio_tungstenite::tungstenite::Message;

type Socket =
    tokio_tungstenite::WebSocketStream<tokio_tungstenite::MaybeTlsStream<tokio::net::TcpStream>>;

async fn spawn_api() -> String {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(lucy_api::serve(listener, lucy_api::loopback::loopback()));
    format!("ws://{address}/robot/stream")
}

fn json_style(message: &Value) -> Value {
    let mut reply = message.clone();
    if let Some(data) = message.pointer("/msg/data").and_then(Value::as_str) {
        let bytes = B64.decode(data).unwrap();
        reply["msg"]["data"] = Value::String(B64.encode(bytes));
    }
    reply
}

async fn spawn_echo() -> String {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(async move {
        while let Ok((tcp, _)) = listener.accept().await {
            tokio::spawn(async move {
                let mut socket = tokio_tungstenite::accept_async(tcp).await.unwrap();
                while let Some(Ok(message)) = socket.next().await {
                    let reply = match message {
                        Message::Text(text) => {
                            let parsed: Value = serde_json::from_str(&text).unwrap();
                            Message::Text(json_style(&parsed).to_string().into())
                        }
                        Message::Binary(bytes) => Message::Binary(bytes),
                        _ => continue,
                    };
                    socket.send(reply).await.unwrap();
                }
            });
        }
    });
    format!("ws://{address}")
}

async fn connect(url: &str) -> Socket {
    let socket = tokio_tungstenite::connect_async(url).await.unwrap().0;
    if let tokio_tungstenite::MaybeTlsStream::Plain(tcp) = socket.get_ref() {
        tcp.set_nodelay(true).unwrap();
    }
    socket
}

fn joint_json(seq: u32) -> Message {
    let names: Vec<String> = (1..=6).map(|i| format!("joint_{i}")).collect();
    let msg = json!({"op": "publish", "topic": "/arm_controller/joint_trajectory", "msg": {
        "header": {"stamp": {"sec": 0, "nanosec": seq}, "frame_id": ""},
        "joint_names": names,
        "points": [{"positions": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6], "velocities": [], "accelerations": [], "effort": [],
                    "time_from_start": {"sec": 0, "nanosec": 50_000_000}}]}});
    Message::Text(msg.to_string().into())
}

fn blob_json(bytes: &[u8]) -> Message {
    Message::Text(json!({"op": "publish", "topic": "/lucy/blob", "msg": {"format": "jpeg", "data": B64.encode(bytes)}}).to_string().into())
}

fn decode_reply(reply: Message) -> usize {
    match reply {
        Message::Text(text) => {
            let value: Value = serde_json::from_str(&text).unwrap();
            value
                .pointer("/msg/data")
                .and_then(Value::as_str)
                .map_or(text.len(), |d| B64.decode(d).unwrap().len())
        }
        Message::Binary(bytes) => {
            JointFrame::decode(&bytes).map_or(bytes.len(), |f| f.joints.len())
        }
        _ => 0,
    }
}

async fn next_reply(socket: &mut Socket) -> Message {
    loop {
        let message = socket.next().await.unwrap().unwrap();
        if message.is_text() || message.is_binary() {
            return message;
        }
    }
}

async fn round_trips(
    socket: &mut Socket,
    messages: impl Iterator<Item = Message>,
    period: Duration,
) -> (Vec<f64>, usize) {
    let mut samples = Vec::new();
    let mut wire = 0;
    let mut tick = tokio::time::interval(period.max(Duration::from_micros(1)));
    for message in messages {
        tick.tick().await;
        wire += message.len();
        let sent = Instant::now();
        socket.send(message).await.unwrap();
        decode_reply(next_reply(socket).await);
        samples.push(sent.elapsed().as_secs_f64() * 1e3);
    }
    (samples, wire)
}

fn report(label: &str, mut samples: Vec<f64>, wire: usize) {
    samples.sort_by(f64::total_cmp);
    let at = |q: f64| samples[((samples.len() - 1) as f64 * q) as usize];
    println!(
        "| {label} | {:.3} | {:.3} | {:.3} | {:.1} |",
        at(0.5),
        at(0.99),
        samples[samples.len() - 1],
        wire as f64 / samples.len() as f64 / 1024.0
    );
}

fn glb_files(root: &str) -> Vec<Vec<u8>> {
    let mut files = Vec::new();
    let mut dirs = vec![std::path::PathBuf::from(root)];
    while let Some(dir) = dirs.pop() {
        for entry in std::fs::read_dir(dir).unwrap().flatten() {
            let path = entry.path();
            if path.is_dir() {
                dirs.push(path);
            } else if path.extension().is_some_and(|e| e == "glb") {
                files.push(std::fs::read(path).unwrap());
            }
        }
    }
    files
}

#[tokio::main]
async fn main() {
    let mesh_root = std::env::args()
        .nth(1)
        .expect("usage: transport_bench <folder of .glb meshes>");
    let api = spawn_api().await;
    let echo = spawn_echo().await;
    let mut binary = connect(&api).await;
    binary.next().await.unwrap().unwrap();
    binary.send(Message::Text("acquire".into())).await.unwrap();
    binary.next().await.unwrap().unwrap();
    let mut text = connect(&echo).await;
    let mut raw = connect(&echo).await;
    let hz100 = Duration::from_millis(10);

    println!("| Path | p50 ms | p99 ms | max ms | KiB per message |\n|---|---|---|---|---|");
    let frames = (0..1000u32).map(|seq| JointFrame {
        seq,
        t_us: 0,
        duration_ms: 50,
        joints: vec![0.1; 6],
    });
    let (s, w) = round_trips(
        &mut binary,
        frames.map(|f| Message::Binary(f.encode().into())),
        hz100,
    )
    .await;
    report("Joints 100 Hz, binary (lucy-api)", s, w);
    let (s, w) = round_trips(&mut text, (0..1000).map(joint_json), hz100).await;
    report("Joints 100 Hz, JSON", s, w);

    let meshes = glb_files(&mesh_root);
    let (s, w) = round_trips(
        &mut raw,
        meshes.iter().map(|m| Message::Binary(m.clone().into())),
        Duration::ZERO,
    )
    .await;
    report(&format!("{} GLB meshes, binary", meshes.len()), s, w);
    let (s, w) = round_trips(
        &mut text,
        meshes.iter().map(|m| blob_json(m)),
        Duration::ZERO,
    )
    .await;
    report(&format!("{} GLB meshes, base64 JSON", meshes.len()), s, w);

    let jpeg: Vec<u8> = (0..60_000u32)
        .map(|i| (i.wrapping_mul(2_654_435_761) >> 24) as u8)
        .collect();
    let fps30 = Duration::from_micros(33_333);
    let (s, w) = round_trips(
        &mut raw,
        (0..300).map(|_| Message::Binary(jpeg.clone().into())),
        fps30,
    )
    .await;
    report("Camera 60 KB JPEG at 30 fps, binary", s, w);
    let (s, w) = round_trips(&mut text, (0..300).map(|_| blob_json(&jpeg)), fps30).await;
    report("Camera 60 KB JPEG at 30 fps, base64 JSON", s, w);
}
