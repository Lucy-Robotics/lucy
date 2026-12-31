#[cfg(unix)]
use std::{io, time::Duration};

#[cfg(unix)]
use serialport::SerialPort;
use serialport::{SerialPortInfo, SerialPortType, UsbPortInfo};

pub(super) fn listed_as_usb(path: &str, vid: u16, pid: u16) -> Vec<SerialPortInfo> {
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

// Android's SELinux denies the TIOCEXCL and flock that serialport takes when it opens a pty.
#[cfg(unix)]
pub(super) fn open(path: &str, timeout: Duration) -> io::Result<Box<dyn SerialPort>> {
    use std::os::fd::{FromRawFd, IntoRawFd};
    use std::os::unix::fs::OpenOptionsExt;

    let file = std::fs::OpenOptions::new()
        .read(true)
        .write(true)
        .custom_flags(libc::O_NOCTTY)
        .open(path)?;
    let mut port = unsafe { serialport::TTYPort::from_raw_fd(file.into_raw_fd()) };
    port.set_timeout(timeout)?;
    Ok(Box::new(port))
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

        let ports = listed_as_usb(&path, 0x1a86, 0x55d3);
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
            serial(&listed_as_usb(&path, 0x1a86, 0x55d3)).as_deref(),
            Some("5A68012896")
        );
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn bridge_port_is_unplugged_while_the_pty_is_missing() {
        assert!(listed_as_usb("/nonexistent/lucy_serial", 0x1a86, 0x55d3).is_empty());
    }
}
