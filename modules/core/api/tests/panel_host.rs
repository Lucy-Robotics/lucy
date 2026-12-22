use std::fs;
use std::net::Ipv4Addr;
use std::path::{Path, PathBuf};

use axum::body::{Body, to_bytes};
use axum::http::header::CONTENT_TYPE;
use axum::http::{Request, StatusCode};
use lucy_api::panel_host::{Setting, listen, saved};
use tower::ServiceExt;

const NOT_THIS_DEVICE: Ipv4Addr = Ipv4Addr::new(192, 0, 2, 1);

fn setting(test: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("lucy_host_{test}_{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    dir.join("panel_host")
}

fn app(file: &Path) -> axum::Router {
    let file = file.to_path_buf();
    let default = Ipv4Addr::LOCALHOST;
    Setting { file, default }.router()
}

async fn put(file: &Path, host: &str) -> StatusCode {
    let request = Request::put("/panel/host")
        .header(CONTENT_TYPE, "application/json")
        .body(Body::from(format!(r#"{{"host":"{host}"}}"#)))
        .unwrap();
    let app = app(file);
    app.oneshot(request).await.unwrap().status()
}

async fn get(file: &Path) -> String {
    let request = Request::get("/panel/host").body(Body::empty()).unwrap();
    let app = app(file);
    let body = app.oneshot(request).await.unwrap().into_body();
    String::from_utf8(to_bytes(body, usize::MAX).await.unwrap().to_vec()).unwrap()
}

#[tokio::test]
async fn the_default_holds_until_a_host_is_saved() {
    let file = setting("save");
    assert_eq!(get(&file).await, r#"{"host":"127.0.0.1"}"#);
    assert_eq!(put(&file, "0.0.0.0").await, StatusCode::NO_CONTENT);
    assert_eq!(get(&file).await, r#"{"host":"0.0.0.0"}"#);
    assert_eq!(saved(&file), Some(Ipv4Addr::UNSPECIFIED));
}

#[tokio::test]
async fn an_address_this_device_does_not_have_is_refused_and_not_saved() {
    let file = setting("refuse");
    let status = put(&file, &NOT_THIS_DEVICE.to_string()).await;
    assert_eq!(status, StatusCode::BAD_REQUEST);
    assert!(put(&file, "my-robot").await.is_client_error());
    assert_eq!(saved(&file), None);
}

#[tokio::test]
async fn the_panel_stays_on_this_device_when_the_saved_address_is_gone() {
    let listeners = listen(NOT_THIS_DEVICE, 0).await.unwrap();
    let hosts: Vec<_> = listeners
        .iter()
        .map(|l| l.local_addr().unwrap().ip())
        .collect();
    assert_eq!(hosts, [Ipv4Addr::LOCALHOST]);
}
