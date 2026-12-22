use axum::extract::{Query, State};
use axum::http::StatusCode;
use axum::http::header::{CONTENT_TYPE, HeaderName};
use axum::response::{IntoResponse, Response};
use serde::Deserialize;
use tokio::sync::oneshot;

use crate::mesh::{MeshError, MeshRequest};
use crate::robot::RobotLink;

pub const ENCODING_HEADER: &str = "x-lucy-mesh-encoding";
const NO_MESHES: &str = "meshes need the ROS link";

#[derive(Deserialize)]
pub struct MeshQuery {
    path: String,
    #[serde(default)]
    quality: String,
}

pub async fn get_mesh(State(link): State<RobotLink>, Query(query): Query<MeshQuery>) -> Response {
    let (reply, answer) = oneshot::channel();
    let request = MeshRequest {
        path: query.path,
        quality: query.quality,
        reply,
    };
    if link.meshes.send(request).is_err() {
        return (StatusCode::SERVICE_UNAVAILABLE, NO_MESHES).into_response();
    }
    match answer.await {
        Ok(Ok(mesh)) => (
            [
                (CONTENT_TYPE, mesh.encoding.content_type()),
                (
                    HeaderName::from_static(ENCODING_HEADER),
                    mesh.encoding.name(),
                ),
            ],
            mesh.bytes,
        )
            .into_response(),
        Ok(Err(MeshError::NotFound(message))) => (StatusCode::NOT_FOUND, message).into_response(),
        Ok(Err(MeshError::Failed(message))) => (StatusCode::BAD_GATEWAY, message).into_response(),
        Err(_) => (StatusCode::SERVICE_UNAVAILABLE, NO_MESHES).into_response(),
    }
}
