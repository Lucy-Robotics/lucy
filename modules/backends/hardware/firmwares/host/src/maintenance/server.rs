//! Transports for the maintenance protocol: one request per line, one reply per line, from
//! clients of this user only. A Unix socket on Linux and macOS, a named pipe on Windows.

mod poll;
#[cfg(unix)]
mod posix;
#[cfg(windows)]
mod windows;

#[cfg(unix)]
pub use posix::{Server, socket_path};
#[cfg(windows)]
pub use windows::{Server, socket_path};

const MAX_CLIENTS: usize = 8;

struct Client<S> {
    stream: S,
    pending: Vec<u8>,
}

impl<S> Client<S> {
    fn new(stream: S) -> Self {
        Self {
            stream,
            pending: Vec::new(),
        }
    }
}
