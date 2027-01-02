use std::collections::BTreeMap;
use std::fs;
use std::net::SocketAddr;
use std::ops::RangeInclusive;
use std::path::Path;

use axum::http::HeaderMap;
use axum::http::header::HOST;
use serde::Deserialize;

/// The ports lucyd gives to the programs of a robot.
pub const INSTANCE_PORTS: RangeInclusive<u16> = 21000..=21999;

const PROXY_HEADERS: [&str; 4] = ["forwarded", "x-forwarded-for", "x-real-ip", "via"];

#[derive(Deserialize)]
struct Instance {
    #[serde(default)]
    port_of: BTreeMap<String, u16>,
}

/// The lucy_api port of the first robot lucyd runs.
pub fn robot_api_port(run: &Path) -> Option<u16> {
    let saved = fs::read(run.join("instances.json")).ok()?;
    let instances: Vec<Instance> = serde_json::from_slice(&saved).ok()?;
    instances
        .iter()
        .flat_map(|instance| &instance.port_of)
        .find(|(unit, _)| unit.starts_with("core.api@"))
        .map(|(_, port)| *port)
}

pub fn websocket_port(run: &Path) -> Option<u16> {
    let address = fs::read_to_string(run.join("lucyd.ws")).ok()?;
    Some(address.trim().parse::<SocketAddr>().ok()?.port())
}

/// lucyd starts and stops robots: only a browser on this machine may reach it. A reverse
/// proxy also connects from this machine, its headers or the public Host tell it apart.
pub fn is_local_browser(peer: SocketAddr, headers: &HeaderMap) -> bool {
    let host = headers.get(HOST).and_then(|host| host.to_str().ok());
    let name = host.map(|host| host.rsplit_once(':').map_or(host, |(name, _)| name));
    peer.ip().to_canonical().is_loopback()
        && matches!(name, Some("localhost" | "127.0.0.1"))
        && !PROXY_HEADERS.iter().any(|name| headers.contains_key(*name))
}
