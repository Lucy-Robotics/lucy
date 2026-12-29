use std::convert::Infallible;

use axum::Json;
use axum::body::Body;
use axum::extract::{Query, State};
use axum::http::StatusCode;
use axum::http::header::{CONTENT_TYPE, HeaderName};
use axum::response::{IntoResponse, Response};
use futures_util::{StreamExt, stream};
use serde::Deserialize;
use tokio::sync::oneshot;

use crate::mesh::{Mesh, MeshError, MeshRequest, stream_frame};
use crate::robot::RobotLink;

pub const ENCODING_HEADER: &str = "x-lucy-mesh-encoding";
const NO_MESHES: &str = "meshes need the ROS link";
const READ_AHEAD: usize = 4;

#[derive(Deserialize)]
pub struct MeshQuery {
    path: String,
    #[serde(default)]
    quality: String,
}

#[derive(Deserialize)]
pub struct MeshesQuery {
    paths: Vec<String>,
    #[serde(default)]
    quality: String,
}

async fn ask(link: &RobotLink, path: String, quality: String) -> Option<Result<Mesh, MeshError>> {
    let (reply, answer) = oneshot::channel();
    let request = MeshRequest {
        path,
        quality,
        reply,
    };
    link.meshes.send(request).ok()?;
    answer.await.ok()
}

pub async fn stream_meshes(
    State(link): State<RobotLink>,
    Json(MeshesQuery { paths, quality }): Json<MeshesQuery>,
) -> Response {
    if link.meshes.is_closed() {
        return (StatusCode::SERVICE_UNAVAILABLE, NO_MESHES).into_response();
    }
    let frames = stream::iter(paths)
        .map(move |path| {
            let (link, quality) = (link.clone(), quality.clone());
            async move {
                let mesh = ask(&link, path, quality).await.and_then(Result::ok);
                Ok::<_, Infallible>(stream_frame(mesh))
            }
        })
        .buffered(READ_AHEAD);
    (
        [(CONTENT_TYPE, "application/octet-stream")],
        Body::from_stream(frames),
    )
        .into_response()
}

pub async fn get_mesh(State(link): State<RobotLink>, Query(query): Query<MeshQuery>) -> Response {
    match ask(&link, query.path, query.quality).await {
        Some(Ok(mesh)) => (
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
        Some(Err(MeshError::NotFound(message))) => (StatusCode::NOT_FOUND, message).into_response(),
        Some(Err(MeshError::Failed(message))) => (StatusCode::BAD_GATEWAY, message).into_response(),
        None => (StatusCode::SERVICE_UNAVAILABLE, NO_MESHES).into_response(),
    }
}
