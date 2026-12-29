use std::path::Path;

use axum::Router;
use axum::http::header::CACHE_CONTROL;
use axum::middleware::map_response;
use axum::response::Response;
use tower_http::compression::CompressionLayer;
use tower_http::services::{ServeDir, ServeFile};

/// The built control panel at `/` and the API under `/api`, where the panel looks for it.
pub fn router(panel: &Path, api: Router) -> Router {
    let index = ServeFile::new(panel.join("index.html"));
    let files = Router::new()
        .fallback_service(ServeDir::new(panel).fallback(index))
        .layer(CompressionLayer::new())
        .layer(map_response(recheck_after_an_update));
    Router::new()
        .nest("/api", api.fallback(unknown_route))
        .fallback_service(files)
}

async fn recheck_after_an_update(mut file: Response) -> Response {
    let no_cache = axum::http::HeaderValue::from_static("no-cache");
    file.headers_mut().insert(CACHE_CONTROL, no_cache);
    file
}

async fn unknown_route() -> axum::http::StatusCode {
    axum::http::StatusCode::NOT_FOUND
}
