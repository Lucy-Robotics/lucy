use std::fs::{File, OpenOptions, TryLockError};
use std::io;
use std::path::Path;

use anyhow::{bail, Context, Result};
use lucyd_proto::address::runtime_dir;

#[cfg(unix)]
const UNSUPPORTED: [i32; 2] = [libc::ENOLCK, libc::ENOTSUP];
#[cfg(windows)]
const UNSUPPORTED: [i32; 2] = [
    windows_sys::Win32::Foundation::ERROR_INVALID_FUNCTION as i32,
    windows_sys::Win32::Foundation::ERROR_NOT_SUPPORTED as i32,
];

pub struct WorkspaceLock {
    _file: File,
}

impl WorkspaceLock {
    pub fn acquire(workspace: &Path) -> Result<WorkspaceLock> {
        let dir = runtime_dir(workspace);
        std::fs::create_dir_all(&dir)
            .with_context(|| format!("cannot create {}", dir.display()))?;
        let path = dir.join("lucyd.lock");
        let file = OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .truncate(false)
            .open(&path)
            .with_context(|| format!("cannot open {}", path.display()))?;
        match file.try_lock() {
            Ok(()) => {}
            Err(TryLockError::WouldBlock) => {
                bail!("another lucyd already holds {}", path.display())
            }
            Err(TryLockError::Error(error)) if is_unsupported(&error) => {
                tracing::warn!(
                    "cannot lock {}, a second lucyd may start on this workspace: {error}",
                    path.display()
                );
            }
            Err(TryLockError::Error(error)) => {
                return Err(error).with_context(|| format!("cannot lock {}", path.display()));
            }
        }
        Ok(WorkspaceLock { _file: file })
    }
}

fn is_unsupported(error: &io::Error) -> bool {
    error.kind() == io::ErrorKind::Unsupported
        || error
            .raw_os_error()
            .is_some_and(|code| UNSUPPORTED.contains(&code))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_disk_without_locks_lets_lucyd_start_unlocked() {
        assert!(is_unsupported(&io::ErrorKind::Unsupported.into()));
        for code in UNSUPPORTED {
            assert!(is_unsupported(&io::Error::from_raw_os_error(code)));
        }
        assert!(!is_unsupported(&io::ErrorKind::PermissionDenied.into()));
    }
}
