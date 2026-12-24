#![cfg(feature = "ros")]

use std::sync::Arc;
use std::time::Duration;

use axum::body::Body;
use axum::http::{Request, StatusCode};
use futures_util::StreamExt;
use lucy_api::ros_node::NodeHandle;
use lucy_api::routes::RouteTable;
use r2r::lucy_msgs::srv::WebRtcOffer;
use r2r::{Context, Node, QosProfile};
use serde_json::json;
use tower::ServiceExt;

const CAMERA: &str = "/test_webrtc/camera/compressed";
const IMAGE_TYPE: &str = "sensor_msgs/msg/CompressedImage";

fn spawn_fake_addon() -> NodeHandle {
    let mut node = Node::create(Context::create().unwrap(), "fake_webrtc", "").unwrap();
    let mut offers = node
        .create_service::<WebRtcOffer::Service>(
            "/lucy/webrtc/offer",
            QosProfile::services_default(),
        )
        .unwrap();
    tokio::spawn(async move {
        while let Some(request) = offers.next().await {
            let offer = request.message.clone();
            let success = offer.offer != "bad";
            let _ = request.respond(WebRtcOffer::Response {
                success,
                answer: format!("answer to {} for {}", offer.offer, offer.topic),
                message: "not an offer".into(),
            });
        }
    });
    NodeHandle::spin(node)
}

fn routes(kinds: &[&str]) -> Arc<RouteTable> {
    let stream: Vec<_> = kinds
        .iter()
        .map(|kind| json!({"kind": kind, "name": "/test_webrtc/*", "type": IMAGE_TYPE}))
        .collect();
    Arc::new(serde_json::from_value(json!({ "stream": stream })).unwrap())
}

async fn post(node: &NodeHandle, kinds: &[&str], topic: &str, offer: &str) -> (StatusCode, String) {
    let request = Request::post(format!("/stream/webrtc?topic={topic}"))
        .body(Body::from(offer.to_owned()))
        .unwrap();
    let app = lucy_api::webrtc::router(node.clone(), routes(kinds));
    let response = app.oneshot(request).await.unwrap();
    let status = response.status();
    let body = axum::body::to_bytes(response.into_body(), 10_000).await;
    (status, String::from_utf8(body.unwrap().to_vec()).unwrap())
}

#[tokio::test(flavor = "multi_thread")]
async fn an_offer_reaches_the_addon_only_for_a_camera_both_modules_declare() {
    let addon = spawn_fake_addon();
    let api = NodeHandle::spin(Node::create(Context::create().unwrap(), "api", "").unwrap());
    let both = ["video", "webrtc"];
    tokio::time::sleep(Duration::from_millis(500)).await;

    let (status, answer) = post(&api, &both, CAMERA, "hello").await;
    assert_eq!(
        (status, answer),
        (StatusCode::OK, format!("answer to hello for {CAMERA}"))
    );
    let (status, message) = post(&api, &both, CAMERA, "bad").await;
    assert_eq!(
        (status, message.as_str()),
        (StatusCode::BAD_GATEWAY, "not an offer")
    );
    for (kinds, topic) in [
        (&both[..], "/secret"),
        (&["video"], CAMERA),
        (&["webrtc"], CAMERA),
    ] {
        let (status, _) = post(&api, kinds, topic, "hello").await;
        assert_eq!(status, StatusCode::NOT_FOUND, "{kinds:?} {topic}");
    }
    addon.stop().await;
    api.stop().await;
}
