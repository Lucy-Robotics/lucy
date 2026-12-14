//! Named-pipe transport. Rust's std has no Unix sockets on Windows, nor does Python's.
//!
//! The pipe runs in `PIPE_NOWAIT` mode so the control loop polls it like the Unix socket: connect,
//! read and write all return at once. Its default security only lets this user, SYSTEM and the
//! administrators write to it, and remote clients are refused.

use std::io::{ErrorKind, Read};
use std::os::windows::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::time::Instant;

use windows_sys::Win32::Foundation::{
    CloseHandle, ERROR_BROKEN_PIPE, ERROR_NO_DATA, ERROR_PIPE_CONNECTED, ERROR_PIPE_NOT_CONNECTED,
    GetLastError, HANDLE, INVALID_HANDLE_VALUE,
};
use windows_sys::Win32::Storage::FileSystem::{
    FILE_FLAG_FIRST_PIPE_INSTANCE, PIPE_ACCESS_DUPLEX, ReadFile, WriteFile,
};
use windows_sys::Win32::System::Pipes::{
    ConnectNamedPipe, CreateNamedPipeW, PIPE_NOWAIT, PIPE_READMODE_BYTE,
    PIPE_REJECT_REMOTE_CLIENTS, PIPE_TYPE_BYTE, PIPE_UNLIMITED_INSTANCES,
};

use super::poll::{REPLY_TIMEOUT, Stream, serve};
use super::{Client, MAX_CLIENTS};
use crate::maintenance::protocol::Request;

const OUT_BUFFER: u32 = 64 * 1024;
const IN_BUFFER: u32 = 4096;

/// `\\.\pipe\lucy-<node>`; firmware_client.py builds the same name.
pub fn socket_path(node: &str) -> PathBuf {
    PathBuf::from(format!(r"\\.\pipe\lucy-{node}"))
}

/// One pipe instance; closing it disconnects its client.
pub struct Pipe(HANDLE);

impl Pipe {
    /// The first instance fails if another process already owns the name, so nobody can sit
    /// on it and receive what calibration sends.
    fn create(name: &[u16], first: bool) -> std::io::Result<Self> {
        let open_mode = PIPE_ACCESS_DUPLEX
            | if first {
                FILE_FLAG_FIRST_PIPE_INSTANCE
            } else {
                0
            };
        let pipe_mode =
            PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_NOWAIT | PIPE_REJECT_REMOTE_CLIENTS;
        let handle = unsafe {
            CreateNamedPipeW(
                name.as_ptr(),
                open_mode,
                pipe_mode,
                PIPE_UNLIMITED_INSTANCES,
                OUT_BUFFER,
                IN_BUFFER,
                0,
                std::ptr::null(),
            )
        };
        if handle == INVALID_HANDLE_VALUE {
            return Err(std::io::Error::last_os_error());
        }
        Ok(Self(handle))
    }

    /// What `ConnectNamedPipe` reports for this listening instance: in PIPE_NOWAIT mode it
    /// never waits, and `ERROR_PIPE_CONNECTED` means a client is there.
    fn connect_state(&self) -> u32 {
        let returned = unsafe { ConnectNamedPipe(self.0, std::ptr::null_mut()) };
        if returned != 0 {
            0
        } else {
            unsafe { GetLastError() }
        }
    }
}

impl Drop for Pipe {
    fn drop(&mut self) {
        unsafe { CloseHandle(self.0) };
    }
}

impl Read for Pipe {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
        let mut read = 0u32;
        let len = buf.len().min(u32::MAX as usize) as u32;
        if unsafe {
            ReadFile(
                self.0,
                buf.as_mut_ptr(),
                len,
                &mut read,
                std::ptr::null_mut(),
            )
        } != 0
        {
            return Ok(read as usize);
        }
        match unsafe { GetLastError() } {
            ERROR_NO_DATA => Err(ErrorKind::WouldBlock.into()),
            ERROR_BROKEN_PIPE | ERROR_PIPE_NOT_CONNECTED => Ok(0),
            _ => Err(std::io::Error::last_os_error()),
        }
    }
}

impl Stream for Pipe {
    fn send(&mut self, mut bytes: &[u8]) -> bool {
        let deadline = Instant::now() + REPLY_TIMEOUT;
        while !bytes.is_empty() {
            let mut written = 0u32;
            let len = bytes.len().min(OUT_BUFFER as usize) as u32;
            if unsafe {
                WriteFile(
                    self.0,
                    bytes.as_ptr(),
                    len,
                    &mut written,
                    std::ptr::null_mut(),
                )
            } == 0
            {
                return false;
            }
            bytes = &bytes[written as usize..];
            if written == 0 {
                if Instant::now() > deadline {
                    return false;
                }
                std::thread::sleep(std::time::Duration::from_millis(1));
            }
        }
        true
    }
}

pub struct Server {
    name: Vec<u16>,
    /// The instance waiting for the next client.
    listening: Pipe,
    pub(super) clients: Vec<Client<Pipe>>,
}

impl Server {
    pub fn bind(path: &Path) -> std::io::Result<Self> {
        let name: Vec<u16> = path.as_os_str().encode_wide().chain([0]).collect();
        let listening = Pipe::create(&name, true)?;
        Ok(Self {
            name,
            listening,
            clients: Vec::new(),
        })
    }

    /// Accept clients and answer every complete request. Never blocks on a silent client.
    pub fn poll(&mut self, mut handle: impl FnMut(Result<Request, String>) -> String) {
        loop {
            let state = self.listening.connect_state();
            // ERROR_NO_DATA: a client came and left before it was accepted, which leaves the
            // instance unusable, so it is replaced like an accepted one.
            if state != ERROR_PIPE_CONNECTED && state != ERROR_NO_DATA {
                break;
            }
            let Ok(next) = Pipe::create(&self.name, false) else {
                break;
            };
            let client = std::mem::replace(&mut self.listening, next);
            if state == ERROR_PIPE_CONNECTED && self.clients.len() < MAX_CLIENTS {
                self.clients.push(Client::new(client));
            }
        }
        self.clients.retain_mut(|client| serve(client, &mut handle));
    }
}
