use std::io;

use tokio::process::{Child, Command};

pub struct Group {
    pgid: libc::pid_t,
}

impl Group {
    pub fn configure(command: &mut Command) {
        command.process_group(0);
    }

    pub fn attach(child: &Child) -> io::Result<Group> {
        let pid = child
            .id()
            .ok_or_else(|| io::Error::other("the child exited before it was grouped"))?;
        Ok(Group {
            pgid: pid as libc::pid_t,
        })
    }

    pub fn terminate(&self) {
        self.signal(libc::SIGTERM);
    }

    pub fn kill(&self) {
        self.signal(libc::SIGKILL);
    }

    fn signal(&self, signal: libc::c_int) {
        if self.pgid > 0 {
            unsafe {
                libc::killpg(self.pgid, signal);
            }
        }
    }
}
