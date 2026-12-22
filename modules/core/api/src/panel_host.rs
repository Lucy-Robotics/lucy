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

/// The address the panel opens on: the one saved in its settings, else `LUCY_PANEL_HOST`.
#[derive(Clone)]
pub struct Setting {
    pub file: PathBuf,
    pub default: Ipv4Addr,
}

impl Setting {
    pub fn from_env() -> Result<Self, String> {
        let default = std::env::var("LUCY_PANEL_HOST").unwrap_or_default();
        let default = match default.trim() {
            "" => Ipv4Addr::LOCALHOST,
            host => host
                .parse()
                .map_err(|e| format!("LUCY_PANEL_HOST {host}: {e}"))?,
        };
        let home = std::env::home_dir().ok_or("no home folder")?;
        let file = data_dir(|name| std::env::var(name).ok(), &home).join("panel_host");
        Ok(Self { file, default })
    }

    pub fn host(&self) -> Ipv4Addr {
        saved(&self.file).unwrap_or(self.default)
    }

    pub fn router(self) -> Router {
        Router::new()
            .route("/panel/host", get(read).put(save))
            .with_state(self)
    }
}

pub fn saved(file: &Path) -> Option<Ipv4Addr> {
    fs::read_to_string(file).ok()?.trim().parse().ok()
}

async fn read(State(setting): State<Setting>) -> Json<PanelHost> {
    let host = setting.host();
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
