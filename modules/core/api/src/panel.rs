use std::path::Path;

use axum::Router;
use tower_http::compression::CompressionLayer;
use tower_http::services::{ServeDir, ServeFile};

/// The built control panel at `/` and the API under `/api`, where the panel looks for it.
pub fn router(panel: &Path, api: Router) -> Router {
    let index = ServeFile::new(panel.join("index.html"));
    let files = Router::new()
        .fallback_service(ServeDir::new(panel).fallback(index))
        .layer(CompressionLayer::new());
    Router::new()
        .nest("/api", api.fallback(unknown_route))
        .fallback_service(files)
}

async fn unknown_route() -> axum::http::StatusCode {
    axum::http::StatusCode::NOT_FOUND
}
