pub mod frame;
pub mod loopback;
pub mod robot;
mod stream;

use axum::Router;
use axum::routing::get;
use tokio::net::TcpListener;

use robot::RobotLink;

pub fn router(link: RobotLink) -> Router {
    Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/robot/stream", get(stream::robot_stream))
        .with_state(link)
}

pub async fn serve(listener: TcpListener, link: RobotLink) -> std::io::Result<()> {
    axum::serve(listener, router(link)).await
}
