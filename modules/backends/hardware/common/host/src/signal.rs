use std::sync::atomic::{AtomicBool, Ordering};

static STOP: AtomicBool = AtomicBool::new(false);

extern "C" fn request_stop(_: libc::c_int) {
    STOP.store(true, Ordering::SeqCst);
}

pub fn install_stop_handler() {
    #[cfg(unix)]
    let signals = [libc::SIGINT, libc::SIGTERM, libc::SIGHUP, libc::SIGQUIT];
    // SIGBREAK (21 in the C runtime, not in the libc crate): the supervisor stops the
    // bridge with Ctrl+Break on Windows, where nothing ever raises SIGTERM.
    #[cfg(windows)]
    let signals = [libc::SIGINT, libc::SIGTERM, 21];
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
