use std::net::{Ipv4Addr, SocketAddr};
use std::path::{Path, PathBuf};

pub const DEFAULT_PORT: u16 = 7420;
pub const DEFAULT_WS_PORT: u16 = 7421;
pub const ADDRESS_ENV: &str = "LUCYD_ADDR";
pub const WS_ADDRESS_ENV: &str = "LUCYD_WS_ADDR";
pub const WORKSPACE_ENV: &str = "LUCY_WORKSPACE";

const CATALOG: &str = "installer/modules.json";

pub fn default_address() -> SocketAddr {
    SocketAddr::from((Ipv4Addr::LOCALHOST, DEFAULT_PORT))
}

pub fn default_ws_address() -> SocketAddr {
    SocketAddr::from((Ipv4Addr::LOCALHOST, DEFAULT_WS_PORT))
}

pub fn runtime_dir(workspace: &Path) -> PathBuf {
    workspace.join(".lucy").join("run")
}

pub fn address_file(workspace: &Path) -> PathBuf {
    runtime_dir(workspace).join("lucyd.addr")
}

pub fn ws_address_file(workspace: &Path) -> PathBuf {
    runtime_dir(workspace).join("lucyd.ws")
}

pub fn catalog_file(workspace: &Path) -> PathBuf {
    workspace.join(CATALOG)
}

pub fn find_workspace(start: &Path) -> Option<PathBuf> {
    if let Some(explicit) = std::env::var_os(WORKSPACE_ENV) {
        return Some(PathBuf::from(explicit));
    }
    start
        .ancestors()
        .find(|dir| catalog_file(dir).is_file())
        .map(Path::to_path_buf)
}

pub fn daemon_address(workspace: Option<&Path>) -> SocketAddr {
    if let Some(addr) = std::env::var(ADDRESS_ENV)
        .ok()
        .and_then(|text| text.trim().parse().ok())
    {
        return addr;
    }
    workspace
        .and_then(|dir| std::fs::read_to_string(address_file(dir)).ok())
        .and_then(|text| text.trim().parse().ok())
        .unwrap_or_else(default_address)
}

pub fn daemon_ws_address(workspace: Option<&Path>) -> SocketAddr {
    if let Some(addr) = std::env::var(WS_ADDRESS_ENV)
        .ok()
        .and_then(|text| text.trim().parse().ok())
    {
        return addr;
    }
    workspace
        .and_then(|dir| std::fs::read_to_string(ws_address_file(dir)).ok())
        .and_then(|text| text.trim().parse().ok())
        .unwrap_or_else(default_ws_address)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn address_file_wins_over_the_default_port() {
        let dir = std::env::temp_dir().join(format!("lucyd-proto-{}", std::process::id()));
        std::fs::create_dir_all(runtime_dir(&dir)).unwrap();
        std::fs::write(address_file(&dir), "127.0.0.1:41234\n").unwrap();
        assert_eq!(daemon_address(Some(&dir)).port(), 41234);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn missing_address_file_falls_back_to_the_default_port() {
        let dir = std::env::temp_dir().join("lucyd-proto-missing");
        assert_eq!(daemon_address(Some(&dir)), default_address());
    }

    #[test]
    fn the_ws_address_file_wins_over_the_default_ws_port() {
        let dir = std::env::temp_dir().join(format!("lucyd-proto-ws-{}", std::process::id()));
        std::fs::create_dir_all(runtime_dir(&dir)).unwrap();
        std::fs::write(ws_address_file(&dir), "127.0.0.1:45678\n").unwrap();
        assert_eq!(daemon_ws_address(Some(&dir)).port(), 45678);
        std::fs::remove_dir_all(&dir).unwrap();
        assert_eq!(daemon_ws_address(Some(&dir)), default_ws_address());
    }
}
