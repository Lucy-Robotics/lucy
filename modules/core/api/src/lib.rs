pub mod frame;
pub mod robot;
mod stream;

use axum::Router;
use axum::routing::get;
use tokio::net::TcpListener;

use robot::{RobotLink, run_loopback};

pub fn router(link: RobotLink) -> Router {
    Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/robot/stream", get(stream::robot_stream))
        .with_state(link)
}

pub async fn serve(listener: TcpListener) -> std::io::Result<()> {
    let link = RobotLink::new();
    tokio::spawn(run_loopback(link.clone()));
    axum::serve(listener, router(link)).await
}
