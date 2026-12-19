use std::io;
use std::time::Duration;

use serialport::{SerialPort, SerialPortInfo};

pub(super) fn available_ports(_vid: u16, _pid: u16) -> serialport::Result<Vec<SerialPortInfo>> {
    serialport::available_ports()
}

pub(super) fn open(
    path: &str,
    baud_rate: u32,
    timeout: Duration,
) -> io::Result<Box<dyn SerialPort>> {
    Ok(serialport::new(path, baud_rate).timeout(timeout).open()?)
}
