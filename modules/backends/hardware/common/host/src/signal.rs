use std::sync::atomic::{AtomicBool, Ordering};

static STOP: AtomicBool = AtomicBool::new(false);

extern "C" fn request_stop(sig: libc::c_int) {
    STOP.store(true, Ordering::SeqCst);
    // Windows' C runtime resets the handler first: a second Ctrl+C would kill the bridge mid-release.
    unsafe { libc::signal(sig, request_stop as *const () as libc::sighandler_t) };
}

#[cfg(windows)]
const SIGBREAK: libc::c_int = 21;

pub fn install_stop_handler() {
    #[cfg(unix)]
    let signals = [libc::SIGINT, libc::SIGTERM, libc::SIGHUP, libc::SIGQUIT];
    #[cfg(windows)]
    let signals = [libc::SIGINT, libc::SIGTERM, SIGBREAK];
    // Its own process group turns Ctrl+C off, and Lucy.exe stops the stack with Ctrl+C.
    #[cfg(windows)]
    unsafe {
        windows_sys::Win32::System::Console::SetConsoleCtrlHandler(None, 0);
    }
    for sig in signals {
        let prev = unsafe { libc::signal(sig, request_stop as *const () as libc::sighandler_t) };
        if prev == libc::SIG_IGN {
            unsafe { libc::signal(sig, libc::SIG_IGN) };
        }
    }
}

pub fn stop_requested() -> bool {
    STOP.load(Ordering::SeqCst)
}
