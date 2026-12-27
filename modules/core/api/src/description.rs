use axum::extract::State;
use axum::http::StatusCode;
use axum::http::header::CONTENT_TYPE;
use axum::response::{IntoResponse, Response};

use crate::robot::RobotLink;

const NO_DESCRIPTION: &str = "no robot description yet";

pub async fn get_description(State(link): State<RobotLink>) -> Response {
    let urdf = link.description.borrow().clone();
    if urdf.is_empty() {
        return (StatusCode::NOT_FOUND, NO_DESCRIPTION).into_response();
    }
    ([(CONTENT_TYPE, "application/xml")], urdf).into_response()
}
