const SIGBREAK: libc::c_int = 21;

pub(super) const STOP_SIGNALS: &[libc::c_int] = &[libc::SIGINT, libc::SIGTERM, SIGBREAK];

// Its own process group turns Ctrl+C off, and Lucy.exe stops the stack with Ctrl+C.
pub(super) fn prepare() {
    unsafe {
        windows_sys::Win32::System::Console::SetConsoleCtrlHandler(None, 0);
    }
}
