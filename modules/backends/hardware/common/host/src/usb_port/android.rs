//! Android gives apps no /dev/ttyACM*: `android/usb_serial_bridge.c` drives the adapter through
//! termux-usb and exposes it as a pty linked at `BRIDGE_PORT`, see docs/INSTALL_ANDROID.md.

use std::io;
use std::time::Duration;

use serialport::{SerialPort, SerialPortInfo, SerialPortType, UsbPortInfo};

const BRIDGE_PORT: &str = "/tmp/lucy_serial";

/// proot-distro passes Android's environment through to Ubuntu.
pub(super) fn active() -> bool {
    cfg!(unix) && std::env::var_os("ANDROID_ROOT").is_some()
}

pub(super) fn ports(vid: u16, pid: u16) -> Vec<SerialPortInfo> {
    bridge_port(BRIDGE_PORT, vid, pid)
}

/// Absent while `path` does not exist, so that a bridge that stops reads as an unplugged
/// adapter. The bridge writes the adapter's USB serial number, which calibration binds the
/// arm to, in `<path>.serial`: a pty has no USB descriptor.
fn bridge_port(path: &str, vid: u16, pid: u16) -> Vec<SerialPortInfo> {
    if !std::path::Path::new(path).exists() {
        return Vec::new();
    }
    let serial_number = std::fs::read_to_string(format!("{path}.serial"))
        .ok()
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty());
    vec![SerialPortInfo {
        port_name: path.to_string(),
        port_type: SerialPortType::UsbPort(UsbPortInfo {
            vid,
            pid,
            serial_number,
            manufacturer: None,
            product: None,
        }),
    }]
}

/// The pty without the TIOCEXCL and flock that `serialport` takes on open: Android's SELinux
/// denies both on a pty. The bridge already made it raw and set the real baud rate.
#[cfg(unix)]
pub(super) fn open(path: &str, timeout: Duration) -> io::Result<Box<dyn SerialPort>> {
    use std::os::fd::{FromRawFd, IntoRawFd};
    use std::os::unix::fs::OpenOptionsExt;

    let file = std::fs::OpenOptions::new()
        .read(true)
        .write(true)
        .custom_flags(libc::O_NOCTTY)
        .open(path)?;
    // from_raw_fd tries the same locks but ignores their failure.
    let mut port = unsafe { serialport::TTYPort::from_raw_fd(file.into_raw_fd()) };
    port.set_timeout(timeout)?;
    Ok(Box::new(port))
}

#[cfg(not(unix))]
pub(super) fn open(_: &str, _: Duration) -> io::Result<Box<dyn SerialPort>> {
    unreachable!("active() is false off unix")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn serial(ports: &[SerialPortInfo]) -> Option<String> {
        match &ports[0].port_type {
            SerialPortType::UsbPort(info) => info.serial_number.clone(),
            _ => unreachable!(),
        }
    }

    #[test]
    fn bridge_port_lists_the_pty_as_the_adapter_with_its_serial_number() {
        let dir = std::env::temp_dir().join(format!("lucy_bridge_{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("lucy_serial").to_string_lossy().into_owned();
        std::fs::write(&path, "").unwrap();

        let ports = bridge_port(&path, 0x1a86, 0x55d3);
        assert_eq!(ports[0].port_name, path);
        assert!(matches!(
            &ports[0].port_type,
            SerialPortType::UsbPort(UsbPortInfo {
                vid: 0x1a86,
                pid: 0x55d3,
                ..
            })
        ));
        assert_eq!(serial(&ports), None);

        std::fs::write(format!("{path}.serial"), "5A68012896\n").unwrap();
        assert_eq!(
            serial(&bridge_port(&path, 0x1a86, 0x55d3)).as_deref(),
            Some("5A68012896")
        );
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn bridge_port_is_unplugged_while_the_pty_is_missing() {
        assert!(bridge_port("/nonexistent/lucy_serial", 0x1a86, 0x55d3).is_empty());
    }
}
