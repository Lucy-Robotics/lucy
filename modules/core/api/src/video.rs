use std::sync::Arc;

use axum::Router;
use axum::body::Bytes;
use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::{Query, State};
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use axum::routing::get;
use futures_util::{Stream, StreamExt};
use r2r::QosProfile;
use r2r::sensor_msgs::msg::CompressedImage;
use serde::Deserialize;
use tokio::sync::watch;

use crate::ros_node::NodeHandle;
use crate::routes::RouteTable;

const MAX_IN_FLIGHT: usize = 2;
const VIDEO: &str = "video";
const IMAGE_TYPE: &str = "sensor_msgs/msg/CompressedImage";

#[derive(Clone)]
struct VideoState {
    node: NodeHandle,
    routes: Arc<RouteTable>,
}

#[derive(Deserialize)]
struct VideoQuery {
    topic: String,
}

pub fn router(node: NodeHandle, routes: Arc<RouteTable>) -> Router {
    Router::new()
        .route("/stream/video", get(open))
        .with_state(VideoState { node, routes })
}

async fn open(
    ws: WebSocketUpgrade,
    Query(query): Query<VideoQuery>,
    State(state): State<VideoState>,
) -> Response {
    let topic = query.topic;
    if state.routes.stream(VIDEO, &topic, IMAGE_TYPE).is_none() {
        let refused = format!("{topic} is not declared as a video stream");
        return (StatusCode::NOT_FOUND, refused).into_response();
    }
    let name = topic.clone();
    let images = state
        .node
        .run(move |node| node.subscribe::<CompressedImage>(&name, QosProfile::sensor_data()))
        .await;
    let Some(Ok(images)) = images else {
        let failed = format!("cannot subscribe to {topic}");
        return (StatusCode::SERVICE_UNAVAILABLE, failed).into_response();
    };
    ws.on_upgrade(move |socket| relay(socket, images))
}

async fn relay(
    mut socket: WebSocket,
    images: impl Stream<Item = CompressedImage> + Unpin + Send + 'static,
) {
    let (latest, mut newest) = watch::channel(None::<Bytes>);
    let feed = tokio::spawn(keep_latest(images, latest));
    let mut in_flight = 0;
    loop {
        tokio::select! {
            changed = newest.changed(), if in_flight < MAX_IN_FLIGHT => {
                if changed.is_err() {
                    break;
                }
                let frame = newest.borrow_and_update().clone();
                let Some(frame) = frame else { continue };
                if socket.send(Message::Binary(frame)).await.is_err() {
                    break;
                }
                in_flight += 1;
            }
            incoming = socket.recv() => match incoming {
                Some(Ok(Message::Close(_))) | Some(Err(_)) | None => break,
                Some(Ok(Message::Text(_))) => in_flight = in_flight.saturating_sub(1),
                Some(Ok(_)) => {}
            },
        }
    }
    feed.abort();
}

async fn keep_latest(
    mut images: impl Stream<Item = CompressedImage> + Unpin,
    latest: watch::Sender<Option<Bytes>>,
) {
    while let Some(image) = images.next().await {
        if latest.send(Some(Bytes::from(image.data))).is_err() {
            return;
        }
    }
}
