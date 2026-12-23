use axum::body::Body;
use axum::http::header::{HOST, ORIGIN};
use axum::http::{Request, StatusCode};
use lucy_api::{loopback::loopback, origin::refuse_foreign_websites, router};
use tower::ServiceExt;

async fn status(public_names: &str, origin: Option<&str>) -> StatusCode {
    let mut request = Request::get("/health");
    if let Some(origin) = origin {
        request = request.header(ORIGIN, origin);
    }
    let request = request.body(Body::empty()).unwrap();
    let app = refuse_foreign_websites(router(loopback()), public_names);
    app.oneshot(request).await.unwrap().status()
}

#[tokio::test]
async fn a_public_website_is_refused() {
    for origin in [
        "https://example.com",
        "http://8.8.8.8",
        "http://100.128.0.1",
        "http://192.168.0.22.example.com:4004",
        "http://localhost.example.com",
        "http://localhost@example.com",
    ] {
        assert_eq!(
            status("", Some(origin)).await,
            StatusCode::FORBIDDEN,
            "{origin}"
        );
    }
}

#[tokio::test]
async fn a_page_that_hides_its_origin_is_refused() {
    for origin in ["null", "", "file://"] {
        assert_eq!(
            status("", Some(origin)).await,
            StatusCode::FORBIDDEN,
            "{origin}"
        );
    }
}

#[tokio::test]
async fn a_client_that_is_not_a_browser_is_accepted() {
    assert_eq!(status("", None).await, StatusCode::OK);
}

#[tokio::test]
async fn a_panel_on_the_local_network_is_accepted() {
    for origin in [
        "http://localhost:4004",
        "http://127.0.0.1:4004",
        "https://192.168.0.5:4004",
        "http://100.87.43.46:4004",
        "http://[::1]:4004",
        "http://[fe80::1]:4004",
        "http://robot.local:4004",
        "http://jetson:4004",
    ] {
        assert_eq!(status("", Some(origin)).await, StatusCode::OK, "{origin}");
    }
}

#[tokio::test]
async fn a_public_name_is_accepted_only_once_declared() {
    let panel = Some("https://Lucy.example.com");
    assert_eq!(status("", panel).await, StatusCode::FORBIDDEN);
    assert_eq!(
        status("other.org, lucy.example.com", panel).await,
        StatusCode::OK
    );
    assert_eq!(status(".example.com", panel).await, StatusCode::OK);
    assert_eq!(
        status(".example.com", Some("https://notexample.com")).await,
        StatusCode::FORBIDDEN
    );
}

#[tokio::test]
async fn a_website_that_points_its_name_at_the_robot_is_refused() {
    let rebound = Request::get("/health")
        .header(HOST, "example.com:4004")
        .header(ORIGIN, "http://example.com:4004")
        .body(Body::empty())
        .unwrap();
    let app = refuse_foreign_websites(router(loopback()), "");
    let reply = app.oneshot(rebound).await.unwrap();
    assert_eq!(reply.status(), StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn a_name_pointed_at_the_robot_is_refused_without_an_origin() {
    for (host, expected) in [
        ("example.com:4004", StatusCode::FORBIDDEN),
        ("localhost:4004", StatusCode::OK),
        ("192.168.0.5:4004", StatusCode::OK),
        ("lucy.example.org", StatusCode::OK),
    ] {
        let request = Request::get("/health")
            .header(HOST, host)
            .body(Body::empty())
            .unwrap();
        let app = refuse_foreign_websites(router(loopback()), "lucy.example.org");
        let reply = app.oneshot(request).await.unwrap();
        assert_eq!(reply.status(), expected, "{host}");
    }
}
