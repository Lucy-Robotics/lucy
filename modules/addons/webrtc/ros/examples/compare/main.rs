use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use axum::body::Bytes;
use axum::extract::ws::WebSocketUpgrade;
use axum::extract::{DefaultBodyLimit, Path, State};
use axum::http::StatusCode;
use axum::response::{Html, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use lucy_webrtc::peer::{self, Jpeg};
use tokio::sync::watch;

#[derive(Clone)]
struct Camera {
    for_webrtc: watch::Sender<Option<Jpeg>>,
    for_websocket: watch::Sender<Option<Bytes>>,
    sent_at_ms: Arc<Mutex<Vec<f64>>>,
    shots: String,
}

#[tokio::main]
async fn main() {
    str0m::crypto::from_feature_flags().install_process_default();
    let mut args = std::env::args().skip(1);
    let frames = args.next().expect("folder of numbered JPEG files");
    let fps: f64 = args.next().expect("frames per second").parse().unwrap();
    let shots = args.next().expect("folder for the captured pictures");
    let mut files: Vec<_> = std::fs::read_dir(frames)
        .unwrap()
        .map(|entry| entry.unwrap().path())
        .collect();
    files.sort();
    let pictures: Vec<_> = files.iter().map(|f| std::fs::read(f).unwrap()).collect();
    let camera = Camera {
        for_webrtc: watch::channel(None).0,
        for_websocket: watch::channel(None).0,
        sent_at_ms: Arc::default(),
        shots,
    };
    tokio::spawn(film(camera.clone(), pictures, fps));
    let app = Router::new()
        .route("/", get(|| async { Html(include_str!("page.html")) }))
        .route("/offer", post(offer))
        .route("/video", get(video))
        .route("/sent", get(sent))
        .route("/cpu", get(cpu))
        .route(
            "/shot/{name}",
            post(shot).layer(DefaultBodyLimit::max(20_000_000)),
        )
        .with_state(camera);
    let listener = tokio::net::TcpListener::bind("0.0.0.0:8000").await.unwrap();
    axum::serve(listener, app).await.unwrap();
}

async fn film(camera: Camera, pictures: Vec<Vec<u8>>, fps: f64) {
    let mut tick = tokio::time::interval(Duration::from_secs_f64(1.0 / fps));
    for picture in pictures.iter().cycle() {
        tick.tick().await;
        let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap();
        let mut sent = camera.sent_at_ms.lock().unwrap();
        sent.push(now.as_secs_f64() * 1000.0);
        drop(sent);
        camera
            .for_webrtc
            .send_replace(Some(Jpeg::new(picture.clone())));
        let bytes = Bytes::from(picture.clone());
        camera.for_websocket.send_replace(Some(bytes));
    }
}

async fn offer(State(camera): State<Camera>, body: String) -> Result<String, (StatusCode, String)> {
    let frames = camera.for_webrtc.subscribe();
    let answer = peer::answer(&body, frames).await;
    answer.map_err(|e| (StatusCode::BAD_REQUEST, e))
}

async fn video(ws: WebSocketUpgrade, State(camera): State<Camera>) -> Response {
    let newest = camera.for_websocket.subscribe();
    ws.on_upgrade(move |socket| lucy_api::video_relay::relay(socket, newest))
}

async fn sent(State(camera): State<Camera>) -> Json<Vec<f64>> {
    Json(camera.sent_at_ms.lock().unwrap().clone())
}

async fn cpu() -> String {
    let stat = std::fs::read_to_string("/proc/self/stat").unwrap_or_default();
    let after_name = stat.rsplit(')').next().unwrap_or_default().to_owned();
    let fields: Vec<&str> = after_name.split_whitespace().collect();
    let ticks = |i: usize| {
        fields
            .get(i)
            .and_then(|f| f.parse::<u64>().ok())
            .unwrap_or(0)
    };
    (ticks(11) + ticks(12)).to_string()
}

async fn shot(State(camera): State<Camera>, Path(name): Path<String>, body: Bytes) {
    let safe = name.chars().all(|c| c.is_ascii_alphanumeric() || c == '_');
    if safe {
        std::fs::write(format!("{}/{name}.png", camera.shots), body).unwrap();
    }
}
