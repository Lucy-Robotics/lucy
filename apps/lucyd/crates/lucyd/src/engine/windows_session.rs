use std::mem::{size_of, zeroed};
use std::ptr::null_mut;

use windows_sys::Win32::Foundation::{CloseHandle, HANDLE, LUID};
use windows_sys::Win32::Security::Authentication::Identity::{
    LsaFreeReturnBuffer, LsaGetLogonSessionData, SECURITY_LOGON_SESSION_DATA,
};
use windows_sys::Win32::Security::{
    GetTokenInformation, TokenStatistics, TOKEN_QUERY, TOKEN_STATISTICS,
};
use windows_sys::Win32::System::Threading::{GetCurrentProcess, OpenProcessToken};

pub fn logon_id() -> Option<String> {
    let session = logon_session()?;
    let logon_time = logon_time(&session)?;
    Some(format!(
        "{:x}-{:x}-{logon_time:x}",
        session.HighPart, session.LowPart
    ))
}

fn logon_session() -> Option<LUID> {
    unsafe {
        let mut token: HANDLE = null_mut();
        if OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut token) == 0 {
            return None;
        }
        let mut statistics: TOKEN_STATISTICS = zeroed();
        let mut length = 0;
        let read = GetTokenInformation(
            token,
            TokenStatistics,
            &mut statistics as *mut _ as *mut _,
            size_of::<TOKEN_STATISTICS>() as u32,
            &mut length,
        );
        CloseHandle(token);
        (read != 0).then_some(statistics.AuthenticationId)
    }
}

fn logon_time(session: &LUID) -> Option<i64> {
    unsafe {
        let mut data: *mut SECURITY_LOGON_SESSION_DATA = null_mut();
        if LsaGetLogonSessionData(session, &mut data) != 0 || data.is_null() {
            return None;
        }
        let time = (*data).LogonTime;
        LsaFreeReturnBuffer(data as *const _);
        Some(time)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_logon_id_is_known_and_does_not_change_between_two_reads() {
        let first = logon_id();
        assert!(first.is_some());
        std::thread::sleep(std::time::Duration::from_millis(50));
        assert_eq!(first, logon_id());
    }
}
