use std::fs;
use std::path::PathBuf;

use axum::Router;
use axum::body::{Body, to_bytes};
use axum::http::{Request, StatusCode};
use tower::ServiceExt;

const INDEX: &str = "<div id=root></div>";

fn built_panel(test: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("lucy_panel_{test}_{}", std::process::id()));
    fs::create_dir_all(dir.join("assets")).unwrap();
    fs::write(dir.join("index.html"), INDEX).unwrap();
    fs::write(dir.join("assets/app.js"), "start()").unwrap();
    dir
}

async fn get(test: &str, path: &str) -> (StatusCode, String) {
    let panel = built_panel(test);
    let api = lucy_api::router(lucy_api::loopback::loopback());
    let app: Router = lucy_api::panel::router(&panel, panel.join("run"), api);
    let request = Request::get(path).body(Body::empty()).unwrap();
    let response = app.oneshot(request).await.unwrap();
    let status = response.status();
    let body = to_bytes(response.into_body(), usize::MAX).await.unwrap();
    fs::remove_dir_all(panel).unwrap();
    (status, String::from_utf8(body.to_vec()).unwrap())
}

#[tokio::test]
async fn a_panel_file_is_served_at_its_path() {
    let reply = get("file", "/assets/app.js").await;
    assert_eq!(reply, (StatusCode::OK, "start()".into()));
}

#[tokio::test]
async fn a_panel_page_is_the_index_so_the_browser_routes_it() {
    let reply = get("page", "/configuration").await;
    assert_eq!(reply, (StatusCode::OK, INDEX.into()));
}

#[tokio::test]
async fn the_api_answers_under_the_path_the_panel_dials() {
    let reply = get("api", "/api/health").await;
    assert_eq!(reply, (StatusCode::OK, "ok".into()));
}

#[tokio::test]
async fn the_api_of_a_robot_is_unavailable_without_a_robot() {
    let reply = get("unknown", "/api/robot/joints").await;
    assert_eq!(
        reply,
        (
            StatusCode::SERVICE_UNAVAILABLE,
            "no robot is running".into()
        )
    );
}

#[tokio::test]
async fn an_updated_panel_replaces_the_one_the_browser_kept() {
    let panel = built_panel("update");
    let request = Request::get("/").body(Body::empty()).unwrap();
    let response = lucy_api::panel::router(&panel, panel.join("run"))
        .oneshot(request)
        .await
        .unwrap();
    fs::remove_dir_all(panel).unwrap();
    assert_eq!(response.headers()["cache-control"], "no-cache");
}

#[tokio::test]
async fn a_path_cannot_leave_the_panel_folder() {
    let (_, body) = get("escape", "/../../etc/hosts").await;
    assert_eq!(body, INDEX);
}

#[tokio::test]
async fn a_panel_file_is_compressed_for_a_browser_that_accepts_it() {
    let panel = built_panel("gzip");
    let script = "start();".repeat(1000);
    fs::write(panel.join("assets/app.js"), &script).unwrap();
    let api = lucy_api::router(lucy_api::loopback::loopback());
    let request = Request::get("/assets/app.js")
        .header("accept-encoding", "gzip")
        .body(Body::empty())
        .unwrap();
    let response = lucy_api::panel::router(&panel, panel.join("run"), api)
        .oneshot(request)
        .await
        .unwrap();
    assert_eq!(response.headers()["content-encoding"], "gzip");
    let body = to_bytes(response.into_body(), usize::MAX).await.unwrap();
    fs::remove_dir_all(panel).unwrap();
    assert!(body.len() < script.len() / 10, "{} bytes", body.len());
}
