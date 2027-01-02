use std::net::IpAddr;
use std::sync::Arc;

use axum::Router;
use axum::extract::{Request, State};
use axum::http::header::{HOST, ORIGIN};
use axum::http::{HeaderMap, HeaderValue, StatusCode, Uri, uri::Authority};
use axum::middleware::{Next, from_fn_with_state};
use axum::response::{IntoResponse, Response};

/// `VITE_ALLOWED_HOST` holds the public names of this Lucy, as for the panel of a clone.
pub fn refuse_foreign_websites(app: Router) -> Router {
    let public_names = std::env::var("VITE_ALLOWED_HOST").unwrap_or_default();
    refuse_websites_except(app, &public_names)
}

pub fn refuse_websites_except(app: Router, public_names: &str) -> Router {
    let names: Arc<[String]> = public_names
        .split(',')
        .map(|name| name.trim().to_ascii_lowercase())
        .filter(|name| !name.is_empty())
        .collect();
    app.layer(from_fn_with_state(names, check))
}

async fn check(
    State(public_names): State<Arc<[String]>>,
    request: Request,
    next: Next,
) -> Response {
    if is_trusted(request.headers(), &public_names) {
        next.run(request).await
    } else {
        (
            StatusCode::FORBIDDEN,
            "this website may not use the robot's API",
        )
            .into_response()
    }
}

fn is_trusted(headers: &HeaderMap, public_names: &[String]) -> bool {
    let accepted = |name: String| is_local(&name) || is_declared(&name, public_names);
    // A browser sends no Origin with a page's own GET: only Host shows a name pointed at the robot.
    headers
        .get(HOST)
        .is_none_or(|host| host_name(host).is_some_and(accepted))
        && headers
            .get(ORIGIN)
            .is_none_or(|origin| website(origin).is_some_and(accepted))
}

fn host_name(host: &HeaderValue) -> Option<String> {
    let authority: Authority = host.to_str().ok()?.parse().ok()?;
    Some(authority.host().to_ascii_lowercase())
}

fn website(origin: &HeaderValue) -> Option<String> {
    let uri: Uri = origin.to_str().ok()?.parse().ok()?;
    uri.scheme()?;
    Some(uri.host()?.to_ascii_lowercase())
}

fn is_declared(host: &str, public_names: &[String]) -> bool {
    public_names
        .iter()
        .any(|name| match name.strip_prefix('.') {
            Some(domain) => host == domain || host.ends_with(name.as_str()),
            None => host == name,
        })
}

fn is_local(host: &str) -> bool {
    let address = host.trim_start_matches('[').trim_end_matches(']');
    match address.parse::<IpAddr>().map(|ip| ip.to_canonical()) {
        Ok(IpAddr::V4(ip)) => {
            let [first, second, ..] = ip.octets();
            let is_shared = first == 100 && (64..128).contains(&second);
            ip.is_loopback() || ip.is_private() || ip.is_link_local() || is_shared
        }
        Ok(IpAddr::V6(ip)) => {
            ip.is_loopback() || ip.is_unique_local() || ip.is_unicast_link_local()
        }
        Err(_) => !host.contains('.') || host.ends_with(".local"),
    }
}
