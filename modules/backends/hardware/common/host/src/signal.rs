use std::sync::atomic::{AtomicBool, Ordering};

static STOP: AtomicBool = AtomicBool::new(false);

extern "C" fn request_stop(sig: libc::c_int) {
    STOP.store(true, Ordering::SeqCst);
    // Windows' C runtime resets the handler first: a second Ctrl+C would kill the bridge mid-release.
    unsafe { libc::signal(sig, request_stop as *const () as libc::sighandler_t) };
}

#[cfg(unix)]
mod posix;
#[cfg(unix)]
use posix::{STOP_SIGNALS, prepare};
#[cfg(windows)]
mod windows;
#[cfg(windows)]
use windows::{STOP_SIGNALS, prepare};

pub fn install_stop_handler() {
    prepare();
    for &sig in STOP_SIGNALS {
        let prev = unsafe { libc::signal(sig, request_stop as *const () as libc::sighandler_t) };
        if prev == libc::SIG_IGN {
            unsafe { libc::signal(sig, libc::SIG_IGN) };
        }
    }
}

pub fn stop_requested() -> bool {
    STOP.load(Ordering::SeqCst)
}
