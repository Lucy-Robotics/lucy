use std::fs;
use std::io;
use std::net::Ipv4Addr;
use std::path::{Path, PathBuf};

use axum::extract::State;
use axum::http::StatusCode;
use axum::routing::get;
use axum::{Json, Router};
use serde::{Deserialize, Serialize};
use tokio::net::TcpListener;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PanelHost {
    pub host: Ipv4Addr,
}

#[derive(Clone)]
struct Setting {
    file: PathBuf,
    default: Ipv4Addr,
}

pub fn saved(file: &Path) -> Option<Ipv4Addr> {
    fs::read_to_string(file).ok()?.trim().parse().ok()
}

pub fn router(file: PathBuf, default: Ipv4Addr) -> Router {
    Router::new()
        .route("/panel/host", get(read).put(save))
        .with_state(Setting { file, default })
}

async fn read(State(setting): State<Setting>) -> Json<PanelHost> {
    let host = saved(&setting.file).unwrap_or(setting.default);
    Json(PanelHost { host })
}

async fn save(
    State(setting): State<Setting>,
    Json(wanted): Json<PanelHost>,
) -> Result<StatusCode, (StatusCode, String)> {
    let host = wanted.host;
    TcpListener::bind((host, 0)).await.map_err(|_| {
        let reason = format!("{host} is not an address of this device");
        (StatusCode::BAD_REQUEST, reason)
    })?;
    write(&setting.file, host)
        .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, format!("not saved: {e}")))?;
    Ok(StatusCode::NO_CONTENT)
}

fn write(file: &Path, host: Ipv4Addr) -> io::Result<()> {
    if let Some(folder) = file.parent() {
        fs::create_dir_all(folder)?;
    }
    fs::write(file, host.to_string())
}

pub async fn listen(host: Ipv4Addr, port: u16) -> io::Result<Vec<TcpListener>> {
    if host.is_unspecified() {
        return Ok(vec![TcpListener::bind((host, port)).await?]);
    }
    let mut listeners = vec![TcpListener::bind((Ipv4Addr::LOCALHOST, port)).await?];
    if host != Ipv4Addr::LOCALHOST {
        match TcpListener::bind((host, port)).await {
            Ok(listener) => listeners.push(listener),
            Err(e) => eprintln!("Control Panel: not open on {host}:{port}, {e}"),
        }
    }
    Ok(listeners)
}

pub fn data_dir(var: impl Fn(&str) -> Option<String>, home: &Path) -> PathBuf {
    let set = |name| var(name).map(|value| value.trim().to_owned());
    match set("LUCY_DATA_DIR").filter(|dir| !dir.is_empty()) {
        Some(dir) => match dir.strip_prefix("~/") {
            Some(rest) => home.join(rest),
            None => PathBuf::from(dir),
        },
        None => set("XDG_DATA_HOME")
            .map(PathBuf::from)
            .filter(|dir| dir.is_absolute())
            .unwrap_or_else(|| home.join(".local").join("share"))
            .join("lucy"),
    }
}
