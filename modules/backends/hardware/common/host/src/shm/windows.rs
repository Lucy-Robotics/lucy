use std::ffi::CString;

use firmware_core::data::SharedTable;
use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
use windows_sys::Win32::System::Memory::{
    FILE_MAP_ALL_ACCESS, MEMORY_BASIC_INFORMATION, MEMORY_MAPPED_VIEW_ADDRESS, MapViewOfFile,
    OpenFileMappingA, UnmapViewOfFile, VirtualQuery,
};

use super::Shm;

/// A named mapping cannot be replaced while a handle to it is open: there is nothing
/// to compare, the bridge leaves it when the controller goes silent instead.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) struct Identity;

pub(super) fn current_identity(_name: &str) -> Result<Option<Identity>, String> {
    Ok(Some(Identity))
}

pub(super) struct Mapping {
    handle: HANDLE,
    view: MEMORY_MAPPED_VIEW_ADDRESS,
}

impl Drop for Mapping {
    fn drop(&mut self) {
        unsafe {
            UnmapViewOfFile(self.view);
            CloseHandle(self.handle);
        }
    }
}

fn mapping_name(name: &str) -> Result<CString, String> {
    CString::new(format!("Local\\{}", name.trim_start_matches('/'))).map_err(|e| e.to_string())
}

pub(super) fn try_attach(name: &str) -> Result<Shm, String> {
    let mapping_name = mapping_name(name)?;
    let handle = unsafe { OpenFileMappingA(FILE_MAP_ALL_ACCESS, 0, mapping_name.as_ptr().cast()) };
    if handle == 0 {
        return Err(std::io::Error::last_os_error().to_string());
    }
    let view = unsafe { MapViewOfFile(handle, FILE_MAP_ALL_ACCESS, 0, 0, 0) };
    if view.Value.is_null() {
        let error = std::io::Error::last_os_error().to_string();
        unsafe { CloseHandle(handle) };
        return Err(error);
    }
    let map = Mapping { handle, view };
    let mut info: MEMORY_BASIC_INFORMATION = unsafe { std::mem::zeroed() };
    if unsafe { VirtualQuery(view.Value, &mut info, size_of::<MEMORY_BASIC_INFORMATION>()) } == 0 {
        return Err(std::io::Error::last_os_error().to_string());
    }
    let table = unsafe { SharedTable::from_raw(view.Value.cast(), info.RegionSize) }
        .map_err(|e| e.to_string())?;

    Ok(Shm {
        table,
        identity: Identity,
        _map: map,
    })
}

#[cfg(test)]
pub(super) struct Segment(HANDLE);

#[cfg(test)]
impl Segment {
    pub(super) fn create(name: &str) -> Self {
        use std::sync::atomic::Ordering;

        use firmware_core::data::ShmHeader;
        use firmware_core::shm_layout::LAYOUT_VERSION;
        use windows_sys::Win32::Foundation::INVALID_HANDLE_VALUE;
        use windows_sys::Win32::System::Memory::{CreateFileMappingA, PAGE_READWRITE};

        let name = mapping_name(name).unwrap();
        let size = ShmHeader::size_for(0) as u32;
        let handle = unsafe {
            CreateFileMappingA(
                INVALID_HANDLE_VALUE,
                std::ptr::null(),
                PAGE_READWRITE,
                0,
                size,
                name.as_ptr().cast(),
            )
        };
        assert_ne!(handle, 0, "{}", std::io::Error::last_os_error());
        let view = unsafe { MapViewOfFile(handle, FILE_MAP_ALL_ACCESS, 0, 0, 0) };
        assert!(!view.Value.is_null(), "{}", std::io::Error::last_os_error());
        let header = unsafe { &*(view.Value as *const ShmHeader) };
        header
            .layout_version
            .store(LAYOUT_VERSION, Ordering::Release);
        unsafe { UnmapViewOfFile(view) };
        Self(handle)
    }
}

#[cfg(test)]
impl Drop for Segment {
    fn drop(&mut self) {
        unsafe { CloseHandle(self.0) };
    }
}
