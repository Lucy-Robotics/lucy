use std::io;
use std::time::Duration;

use serialport::{SerialPort, SerialPortInfo};

#[cfg(unix)]
use super::android;
use super::native;

#[cfg(unix)]
fn on_android() -> bool {
    std::env::var_os("ANDROID_ROOT").is_some()
}

pub(super) fn available_ports(vid: u16, pid: u16) -> serialport::Result<Vec<SerialPortInfo>> {
    #[cfg(unix)]
    if on_android() {
        return android::available_ports(vid, pid);
    }
    native::available_ports(vid, pid)
}

pub(super) fn open(
    path: &str,
    baud_rate: u32,
    timeout: Duration,
) -> io::Result<Box<dyn SerialPort>> {
    #[cfg(unix)]
    if on_android() {
        return android::open(path, timeout);
    }
    native::open(path, baud_rate, timeout)
}
