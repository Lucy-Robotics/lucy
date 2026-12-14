//! Local socket for calibration tooling: bus health and EEPROM homing.
//!
//! One request per line, one JSON reply per line. This firmware owns the serial port, so anything
//! that needs the bus outside the control loop has to come through here. [`protocol`] defines the
//! wire format; [`server`] carries it over a Unix socket.

mod protocol;
#[cfg(unix)]
mod server;

// shortcut: no maintenance socket on Windows (Rust std has no Unix sockets), so calibration
// cannot reach the bus there; upgrade to a named pipe once calibration runs on Windows.
#[cfg(not(unix))]
mod server {
    use std::path::{Path, PathBuf};

    use super::protocol::Request;

    pub fn socket_path(node: &str) -> PathBuf {
        std::env::temp_dir().join(format!("lucy-{node}.sock"))
    }

    pub struct Server;

    impl Server {
        pub fn bind(_: &Path) -> std::io::Result<Self> {
            Err(std::io::ErrorKind::Unsupported.into())
        }

        pub fn poll(&mut self, _: impl FnMut(Result<Request, String>) -> String) {}
    }
}

// Not wired into main() until the next PR in the stack lands the handler.
#[allow(unused_imports)]
pub use protocol::{ProtectionEntry, Request, RestoreEntry, json_error, json_string};
#[allow(unused_imports)]
pub use server::{Server, socket_path};
