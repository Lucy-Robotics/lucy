use std::io;
use std::process::Stdio;
use std::sync::Arc;

use tokio::io::{AsyncBufReadExt, AsyncRead, BufReader};
use tokio::process::Command;

use crate::fsm::Exit;
use crate::logs::UnitLog;
use crate::unit::UnitDef;

mod program;
#[cfg(unix)]
mod unix;
#[cfg(unix)]
use unix::Group;
#[cfg(windows)]
mod windows;
#[cfg(windows)]
use windows::Group;

pub use program::resolve;

pub struct Supervised {
    pid: u32,
    group: Arc<Group>,
}

impl Supervised {
    pub fn pid(&self) -> u32 {
        self.pid
    }

    pub fn terminate(&self) {
        self.group.terminate();
    }

    pub fn kill(&self) {
        self.group.kill();
    }
}

/// SIGKILL a whole process group by its pgid (unix; no-op on Windows, where the
/// job object already kills the children when the daemon dies).
#[cfg(unix)]
pub fn kill_group(pgid: u32) {
    if pgid > 0 {
        unsafe {
            libc::killpg(pgid as libc::pid_t, libc::SIGKILL);
        }
    }
}

#[cfg(windows)]
pub fn kill_group(_pid: u32) {}

pub fn spawn(
    def: &UnitDef,
    log: Arc<UnitLog>,
    on_exit: impl FnOnce(Exit) + Send + 'static,
) -> io::Result<Supervised> {
    let mut command = Command::new(resolve(&def.exec[0], &def.env));
    command
        .args(&def.exec[1..])
        .current_dir(&def.cwd)
        .env("PYTHONUNBUFFERED", "1")
        .envs(&def.env)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    Group::configure(&mut command);
    let mut child = command.spawn()?;
    let pid = child.id().unwrap_or_default();
    let group = Arc::new(Group::attach(&child)?);
    if let Some(stdout) = child.stdout.take() {
        tokio::spawn(drain(stdout, log.clone()));
    }
    if let Some(stderr) = child.stderr.take() {
        tokio::spawn(drain(stderr, log));
    }
    let reaper = group.clone();
    tokio::spawn(async move {
        let exit = match child.wait().await {
            Ok(status) => status.code().map_or(Exit::Signal, Exit::Code),
            Err(_) => Exit::Signal,
        };
        reaper.kill();
        on_exit(exit);
    });
    Ok(Supervised { pid, group })
}

async fn drain(stream: impl AsyncRead + Unpin, log: Arc<UnitLog>) {
    let mut reader = BufReader::new(stream);
    let mut buffer = Vec::new();
    while matches!(reader.read_until(b'\n', &mut buffer).await, Ok(n) if n > 0) {
        let line = String::from_utf8_lossy(&buffer);
        log.push(line.trim_end_matches(['\n', '\r']).to_string());
        buffer.clear();
    }
}
