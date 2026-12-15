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

pub fn socket_path(node: &str) -> PathBuf {
    PathBuf::from(format!(r"\\.\pipe\lucy-{node}"))
}

pub struct Pipe(HANDLE);

impl Pipe {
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

    pub fn poll(&mut self, mut handle: impl FnMut(Result<Request, String>) -> String) {
        loop {
            let state = self.listening.connect_state();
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

#[cfg(test)]
mod tests {
    use std::fs::{File, OpenOptions};
    use std::io::{BufRead, BufReader, Write};

    use super::*;

    fn pipe_path(case: &str) -> PathBuf {
        socket_path(&format!("test-{}-{case}", std::process::id()))
    }

    fn open_client(path: &Path) -> File {
        OpenOptions::new()
            .read(true)
            .write(true)
            .open(path)
            .unwrap()
    }

    fn answer_status(server: &mut Server) {
        server.poll(|request| match request {
            Ok(Request::Status) => "{\"ok\":true}".to_string(),
            _ => "{\"error\":\"bad_request\"}".to_string(),
        });
    }

    #[test]
    fn request_over_the_pipe_gets_its_reply() {
        let path = pipe_path("reply");
        let mut server = Server::bind(&path).unwrap();
        let mut client = open_client(&path);
        client.write_all(b"status\n").unwrap();

        answer_status(&mut server);

        let mut reply = String::new();
        BufReader::new(client).read_line(&mut reply).unwrap();
        assert_eq!(reply, "{\"ok\":true}\n");
    }

    #[test]
    fn client_leaving_before_it_is_accepted_leaves_the_pipe_usable() {
        let path = pipe_path("gone");
        let mut server = Server::bind(&path).unwrap();
        drop(open_client(&path));
        answer_status(&mut server);

        let mut client = open_client(&path);
        client.write_all(b"status\n").unwrap();
        answer_status(&mut server);

        let mut reply = String::new();
        BufReader::new(client).read_line(&mut reply).unwrap();
        assert_eq!(reply, "{\"ok\":true}\n");
    }

    #[test]
    fn second_server_on_the_same_name_is_refused() {
        let path = pipe_path("taken");
        let _server = Server::bind(&path).unwrap();
        assert!(Server::bind(&path).is_err());
    }
}
