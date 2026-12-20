pub mod bridge;
pub mod controllers;
pub mod delegation;
pub mod frame;
pub mod journal;
pub mod loopback;
pub mod mesh;
pub mod mesh_route;
pub mod panel;
pub mod recent_path;
pub mod robot;
#[cfg(feature = "ros")]
pub mod ros_delegation;
#[cfg(feature = "ros")]
pub mod ros_link;
#[cfg(feature = "ros")]
pub mod ros_node;
pub mod routes;
mod stream;
#[cfg(feature = "ros")]
mod trajectories;
#[cfg(feature = "ros")]
pub mod video;
pub mod video_relay;
#[cfg(feature = "ros")]
pub mod webrtc;

use axum::routing::get;
use axum::{Json, Router};
use tokio::net::TcpListener;

use robot::RobotLink;

pub fn router(link: RobotLink) -> Router {
    Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/robot/joints", get(joint_names))
        .route("/robot/mesh", get(mesh_route::get_mesh))
        .route("/robot/stream", get(stream::robot_stream))
        .with_state(link)
}

async fn joint_names(
    axum::extract::State(link): axum::extract::State<RobotLink>,
) -> Json<Vec<String>> {
    Json(link.joint_names.borrow().clone())
}

pub async fn serve(listener: TcpListener, link: RobotLink) -> std::io::Result<()> {
    axum::serve(listener, router(link)).await
}
