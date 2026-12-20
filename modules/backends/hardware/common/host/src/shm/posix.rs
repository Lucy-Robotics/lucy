use std::ffi::CString;
use std::fs::{File, OpenOptions};
use std::os::fd::FromRawFd;

use firmware_core::data::{SharedTable, ShmHeader};

use super::Shm;

pub(super) type Mapping = memmap2::MmapMut;

fn open_segment(name: &str) -> Result<File, String> {
    if super::is_file_path(name) {
        return OpenOptions::new()
            .read(true)
            .write(true)
            .open(name)
            .map_err(|e| e.to_string());
    }
    let c_name = CString::new(name).map_err(|e| e.to_string())?;
    let fd = unsafe { libc::shm_open(c_name.as_ptr(), libc::O_RDWR, 0) };
    if fd == -1 {
        return Err(std::io::Error::last_os_error().to_string());
    }
    Ok(unsafe { File::from_raw_fd(fd) })
}

pub(super) fn try_attach(name: &str) -> Result<Shm, String> {
    let file = open_segment(name)?;

    let len = file.metadata().map_err(|e| e.to_string())?.len() as usize;
    if len < size_of::<ShmHeader>() {
        return Err(format!("{name} is {len} bytes, not initialized yet"));
    }

    let mut map = unsafe { memmap2::MmapMut::map_mut(&file) }.map_err(|e| e.to_string())?;
    let table =
        unsafe { SharedTable::from_raw(map.as_mut_ptr(), map.len()) }.map_err(str::to_string)?;

    Ok(Shm { table, _map: map })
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
        unsafe { libc::close(fd) };
        Self(name)
    }
}

#[cfg(test)]
impl Drop for Segment {
    fn drop(&mut self) {
        unsafe { libc::shm_unlink(self.0.as_ptr()) };
    }
}
