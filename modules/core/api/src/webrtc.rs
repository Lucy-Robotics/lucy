use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::extract::{Query, State};
use axum::http::StatusCode;
use axum::routing::post;
use r2r::lucy_msgs::srv::WebRtcOffer;
use r2r::{Client, QosProfile};
use serde::Deserialize;
use tokio::sync::OnceCell;
use tokio::time::timeout;

use crate::ros_node::{NODE_GONE, NodeHandle};
use crate::routes::RouteTable;
use crate::video::{IMAGE_TYPE, VIDEO};

const WEBRTC: &str = "webrtc";
const OFFER_SERVICE: &str = "/lucy/webrtc/offer";
const ANSWER_TIMEOUT: Duration = Duration::from_secs(2);

type Refusal = (StatusCode, String);

#[derive(Clone)]
struct WebRtcState {
    node: NodeHandle,
    routes: Arc<RouteTable>,
    addon: Arc<OnceCell<Client<WebRtcOffer::Service>>>,
}

#[derive(Deserialize)]
struct Camera {
    topic: String,
}

pub fn router(node: NodeHandle, routes: Arc<RouteTable>) -> Router {
    let state = WebRtcState {
        node,
        routes,
        addon: Arc::default(),
    };
    Router::new()
        .route("/stream/webrtc", post(open))
        .with_state(state)
}

async fn open(
    Query(Camera { topic }): Query<Camera>,
    State(state): State<WebRtcState>,
    offer: String,
) -> Result<String, Refusal> {
    let declared = |kind| state.routes.stream(kind, &topic, IMAGE_TYPE).is_some();
    if !declared(VIDEO) || !declared(WEBRTC) {
        let refused = format!("{topic} is not declared as a WebRTC stream");
        return Err((StatusCode::NOT_FOUND, refused));
    }
    let unavailable = |e: String| (StatusCode::SERVICE_UNAVAILABLE, e);
    let addon = state
        .addon
        .get_or_try_init(|| connect(&state.node))
        .await
        .map_err(unavailable)?;
    let pending = addon
        .request(&WebRtcOffer::Request { topic, offer })
        .map_err(|e| unavailable(e.to_string()))?;
    let response = timeout(ANSWER_TIMEOUT, pending)
        .await
        .map_err(|_| unavailable("the WebRTC addon did not answer".into()))?
        .map_err(|e| unavailable(e.to_string()))?;
    match response.success {
        true => Ok(response.answer),
        false => Err((StatusCode::BAD_GATEWAY, response.message)),
    }
}

async fn connect(node: &NodeHandle) -> Result<Client<WebRtcOffer::Service>, String> {
    node.run(|node| {
        node.create_client::<WebRtcOffer::Service>(OFFER_SERVICE, QosProfile::services_default())
    })
    .await
    .ok_or(NODE_GONE)?
    .map_err(|e| e.to_string())
}
