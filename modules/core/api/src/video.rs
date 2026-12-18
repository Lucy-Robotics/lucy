use std::sync::Arc;

use axum::Router;
use axum::body::Bytes;
use axum::extract::ws::{WebSocket, WebSocketUpgrade};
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
use crate::video_relay;

pub(crate) const VIDEO: &str = "video";
pub(crate) const IMAGE_TYPE: &str = "sensor_msgs/msg/CompressedImage";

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
    ws.on_upgrade(move |socket| relay_images(socket, images))
}

async fn relay_images(
    socket: WebSocket,
    images: impl Stream<Item = CompressedImage> + Unpin + Send + 'static,
) {
    let (latest, newest) = watch::channel(None::<Bytes>);
    let feed = tokio::spawn(keep_latest(images, latest));
    video_relay::relay(socket, newest).await;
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
