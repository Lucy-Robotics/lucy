use std::net::Ipv4Addr;

use axum::body::Body;
use axum::extract::Request;
use axum::http::uri::PathAndQuery;
use axum::http::{StatusCode, Uri};
use axum::response::{IntoResponse, Response};
use hyper::upgrade::OnUpgrade;
use hyper_util::rt::TokioIo;
use tokio::io::copy_bidirectional;
use tokio::net::TcpStream;

/// Sends the request to `path` on a program of this machine, WebSockets included.
pub async fn forward(port: u16, path: &str, request: Request) -> Response {
    match exchange(port, path, request).await {
        Ok(response) => response,
        Err(e) => (StatusCode::BAD_GATEWAY, format!("port {port}: {e}")).into_response(),
    }
}

async fn exchange(
    port: u16,
    path: &str,
    mut request: Request,
) -> Result<Response, Box<dyn std::error::Error + Send + Sync>> {
    let target = match request.uri().query() {
        Some(query) => format!("{path}?{query}"),
        None => path.to_owned(),
    };
    *request.uri_mut() = Uri::from(target.parse::<PathAndQuery>()?);
    let stream = TcpStream::connect((Ipv4Addr::LOCALHOST, port)).await?;
    stream.set_nodelay(true)?;
    let (mut sender, connection) =
        hyper::client::conn::http1::handshake(TokioIo::new(stream)).await?;
    tokio::spawn(connection.with_upgrades());
    let browser = hyper::upgrade::on(&mut request);
    let mut response = sender.send_request(request).await?;
    if response.status() == StatusCode::SWITCHING_PROTOCOLS {
        let program = hyper::upgrade::on(&mut response);
        tokio::spawn(join(browser, program));
    }
    Ok(response.map(Body::new))
}

async fn join(browser: OnUpgrade, program: OnUpgrade) {
    if let Ok((browser, program)) = tokio::try_join!(browser, program) {
        let _ = copy_bidirectional(&mut TokioIo::new(browser), &mut TokioIo::new(program)).await;
    }
}
