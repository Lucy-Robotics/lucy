use std::ffi::CString;
use std::fs::{File, OpenOptions};
use std::os::fd::FromRawFd;
use std::os::unix::fs::MetadataExt;

use firmware_core::data::{SharedTable, ShmHeader};

use super::Shm;

pub(super) type Mapping = memmap2::MmapMut;

/// Device and inode of a segment. Both a file and a POSIX shm object get a new inode
/// when lucy_ros2_control_hardware unlinks and recreates them; the old inode cannot be reused
/// while a bridge still maps it.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) struct Identity {
    dev: u64,
    ino: u64,
}

fn identity(file: &File) -> Result<Identity, String> {
    let meta = file.metadata().map_err(|e| e.to_string())?;
    Ok(Identity {
        dev: meta.dev(),
        ino: meta.ino(),
    })
}

/// Identity of the segment `name` names now: `None` once it is gone.
pub(super) fn current_identity(name: &str) -> Result<Option<Identity>, String> {
    match open_segment(name) {
        Ok(file) => identity(&file).map(Some),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e.to_string()),
    }
}

fn open_segment(name: &str) -> std::io::Result<File> {
    if super::is_file_path(name) {
        return OpenOptions::new().read(true).write(true).open(name);
    }
    let c_name = CString::new(name).map_err(std::io::Error::other)?;
    let fd = unsafe { libc::shm_open(c_name.as_ptr(), libc::O_RDWR, 0) };
    if fd == -1 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(unsafe { File::from_raw_fd(fd) })
}

pub(super) fn try_attach(name: &str) -> Result<Shm, String> {
    let file = open_segment(name).map_err(|e| e.to_string())?;
    let identity = identity(&file)?;

    let len = file.metadata().map_err(|e| e.to_string())?.len() as usize;
    if len < size_of::<ShmHeader>() {
        return Err(format!("{name} is {len} bytes, not initialized yet"));
    }

    let mut map = unsafe { memmap2::MmapMut::map_mut(&file) }.map_err(|e| e.to_string())?;
    let table =
        unsafe { SharedTable::from_raw(map.as_mut_ptr(), map.len()) }.map_err(|e| e.to_string())?;

    Ok(Shm {
        table,
        identity,
        _map: map,
    })
}

#[cfg(test)]
pub(crate) fn write_layout_version(file: &File) {
    use firmware_core::shm_layout::{LAYOUT_VERSION, LAYOUT_VERSION_OFFSET};

    let mut map = unsafe { memmap2::MmapMut::map_mut(file) }.unwrap();
    map[LAYOUT_VERSION_OFFSET..][..4].copy_from_slice(&LAYOUT_VERSION.to_ne_bytes());
}

#[cfg(test)]
pub(super) struct Segment(CString);

#[cfg(test)]
impl Segment {
    pub(super) fn create(name: &str) -> Self {
        let name = CString::new(name).unwrap();
        let fd = unsafe { libc::shm_open(name.as_ptr(), libc::O_CREAT | libc::O_RDWR, 0o600) };
        assert_ne!(fd, -1, "{}", std::io::Error::last_os_error());
        let size = ShmHeader::size_for(0) as libc::off_t;
        assert_eq!(unsafe { libc::ftruncate(fd, size) }, 0);
        write_layout_version(&unsafe { File::from_raw_fd(fd) });
        Self(name)
    }
}

#[cfg(test)]
impl Drop for Segment {
    fn drop(&mut self) {
        unsafe { libc::shm_unlink(self.0.as_ptr()) };
    }
}
