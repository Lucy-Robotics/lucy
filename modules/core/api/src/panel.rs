use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use axum::Router;
use axum::extract::{ConnectInfo, Path as UrlPath, Request, State};
use axum::http::header::CACHE_CONTROL;
use axum::http::{HeaderValue, StatusCode};
use axum::middleware::map_response;
use axum::response::{IntoResponse, Response};
use axum::routing::any;
use tower_http::compression::CompressionLayer;
use tower_http::services::{ServeDir, ServeFile};

use crate::{lucyd, relay};

/// The built control panel at `/`, with or without a robot. It relays what the panel asks to
/// lucyd and to the robots, found in `run`, the folder lucyd writes. `own_api` answers first under `/api`.
pub fn router(panel: &Path, run: PathBuf, own_api: Router) -> Router {
    let run: Arc<Path> = run.into();
    let index = ServeFile::new(panel.join("index.html"));
    let files = Router::new()
        .fallback_service(ServeDir::new(panel).fallback(index))
        .layer(CompressionLayer::new())
        .layer(map_response(recheck_after_an_update));
    let robot = Router::new().fallback(robot_api).with_state(run.clone());
    Router::new()
        .route("/lucyd", any(lucyd_socket))
        .route("/api-port/{port}/{*path}", any(instance_api))
        .with_state(run)
        .nest("/api", own_api.fallback_service(robot))
        .fallback_service(files)
}

async fn recheck_after_an_update(mut file: Response) -> Response {
    let no_cache = HeaderValue::from_static("no-cache");
    file.headers_mut().insert(CACHE_CONTROL, no_cache);
    file
}

async fn robot_api(State(run): State<Arc<Path>>, request: Request) -> Response {
    let Some(port) = lucyd::robot_api_port(&run) else {
        return (StatusCode::SERVICE_UNAVAILABLE, "no robot is running").into_response();
    };
    let path = request.uri().path().to_owned();
    relay::forward(port, &path, request).await
}

async fn instance_api(UrlPath((port, path)): UrlPath<(u16, String)>, request: Request) -> Response {
    if !lucyd::INSTANCE_PORTS.contains(&port) {
        return StatusCode::NOT_FOUND.into_response();
    }
    relay::forward(port, &format!("/{path}"), request).await
}

async fn lucyd_socket(
    State(run): State<Arc<Path>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    request: Request,
) -> Response {
    if !lucyd::is_local_browser(peer, request.headers()) {
        return (StatusCode::FORBIDDEN, "open the panel on localhost").into_response();
    }
    match lucyd::websocket_port(&run) {
        Some(port) => relay::forward(port, "/", request).await,
        None => (StatusCode::SERVICE_UNAVAILABLE, "lucyd is not running").into_response(),
    }
}
