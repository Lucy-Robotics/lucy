use std::io;
use std::path::Path;
use std::time::Duration;

use serialport::{SerialPort, SerialPortInfo};

use super::pty;

const ANDROID_BRIDGE_PORT: &str = "/tmp/lucy_serial";
const EMULATED_USB_DIR: &str = "LUCY_EMULATED_USB";

fn virtual_port() -> Option<String> {
    if cfg!(android_bridge) {
        return Some(ANDROID_BRIDGE_PORT.to_string());
    }
    let emulated_usb = std::env::var_os(EMULATED_USB_DIR)?;
    let port = Path::new(&emulated_usb).join("port");
    Some(port.to_string_lossy().into_owned())
}

pub(super) fn available_ports(vid: u16, pid: u16) -> serialport::Result<Vec<SerialPortInfo>> {
    match virtual_port() {
        Some(path) => Ok(pty::listed_as_usb(&path, vid, pid)),
        None => serialport::available_ports(),
    }
}

pub(super) fn open(
    path: &str,
    baud_rate: u32,
    timeout: Duration,
) -> io::Result<Box<dyn SerialPort>> {
    #[cfg(unix)]
    if virtual_port().is_some() {
        return pty::open(path, timeout);
    }
    Ok(serialport::new(path, baud_rate).timeout(timeout).open()?)
}
