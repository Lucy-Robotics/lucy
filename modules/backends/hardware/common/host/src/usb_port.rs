use std::io::{self, Read, Write};
use std::time::{Duration, Instant};

use serialport::{SerialPort, SerialPortInfo, SerialPortType, UsbPortInfo};

pub use serialport::ClearBuffer;

use serial::SerialChannel;

#[cfg_attr(not(android_bridge), allow(dead_code))]
#[cfg(any(android_bridge, all(test, unix)))]
mod android;
#[cfg(not(android_bridge))]
mod native;

#[cfg(android_bridge)]
use android as platform;
#[cfg(not(android_bridge))]
use native as platform;

const RECONNECT_PERIOD: Duration = Duration::from_millis(500);
const IO_TIMEOUT: Duration = Duration::from_millis(50);

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UsbPortConfig {
    pub target_vid: u16,
    pub target_pid: u16,
    pub serial_number: Option<String>,
    pub baud_rate: u32,
    pub clear_buffer: ClearBuffer,
    pub io_timeout: Duration,
}

impl UsbPortConfig {
    pub fn new(target_vid: u16, target_pid: u16, baud_rate: u32) -> Self {
        Self {
            target_vid,
            target_pid,
            serial_number: None,
            baud_rate,
            clear_buffer: ClearBuffer::Input,
            io_timeout: IO_TIMEOUT,
        }
    }

    pub fn with_clear_buffer(self, clear_buffer: ClearBuffer) -> Self {
        Self {
            clear_buffer,
            ..self
        }
    }

    pub fn with_io_timeout(self, io_timeout: Duration) -> Self {
        Self { io_timeout, ..self }
    }

    pub fn with_serial_number(self, serial_number: Option<String>) -> Self {
        Self {
            serial_number,
            ..self
        }
    }

    pub fn present(&self) -> bool {
        self.find().is_ok()
    }

    fn find(&self) -> io::Result<SerialPortInfo> {
        platform::available_ports(self.target_vid, self.target_pid)
            .map_err(io::Error::other)?
            .into_iter()
            .find(|p| match &p.port_type {
                SerialPortType::UsbPort(UsbPortInfo {
                    vid,
                    pid,
                    serial_number,
                    ..
                }) => {
                    *vid == self.target_vid
                        && *pid == self.target_pid
                        && self
                            .serial_number
                            .as_ref()
                            .is_none_or(|s| serial_number.as_ref() == Some(s))
                }
                _ => false,
            })
            .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "no matching device"))
    }

    fn open(&self) -> io::Result<(String, Box<dyn SerialPort>)> {
        let port_info = self.find()?;

        let port = platform::open(&port_info.port_name, self.baud_rate, self.io_timeout)?;
        port.clear(ClearBuffer::All)?;
        Ok((port_info.port_name, port))
    }
}

/// A connected USB serial device matching a vendor/product id.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Adapter {
    pub port_name: String,
    /// USB iSerial, absent on some clone adapters.
    pub serial: Option<String>,
}

/// Every currently connected device matching `target_vid`/`target_pid`. Empty if the ports
/// cannot be listed.
pub fn list_adapters(target_vid: u16, target_pid: u16) -> Vec<Adapter> {
    let adapters = platform::available_ports(target_vid, target_pid)
        .unwrap_or_default()
        .into_iter()
        .filter_map(|port| match port.port_type {
            SerialPortType::UsbPort(UsbPortInfo {
                vid,
                pid,
                serial_number,
                ..
            }) if vid == target_vid && pid == target_pid => Some(Adapter {
                port_name: port.port_name,
                serial: serial_number,
            }),
            _ => None,
        })
        .collect();
    without_dial_in_twins(adapters)
}

fn without_dial_in_twins(adapters: Vec<Adapter>) -> Vec<Adapter> {
    let callouts: Vec<String> = adapters
        .iter()
        .filter_map(|a| a.port_name.strip_prefix("/dev/cu.").map(str::to_owned))
        .collect();
    adapters
        .into_iter()
        .filter(|a| {
            !a.port_name
                .strip_prefix("/dev/tty.")
                .is_some_and(|name| callouts.iter().any(|c| c == name))
        })
        .collect()
}

pub struct UsbPort {
    config: UsbPortConfig,
    port: Option<Box<dyn SerialPort>>,
    last_attempt: Option<Instant>,
    last_error: Option<String>,
}

impl UsbPort {
    pub fn new(config: UsbPortConfig) -> Self {
        let mut port = Self {
            config,
            port: None,
            last_attempt: None,
            last_error: None,
        };
        port.reconnect();
        port
    }

    pub fn connected(&self) -> bool {
        self.port.is_some()
    }

    pub fn read_available(&mut self, buffer: &mut [u8]) -> io::Result<usize> {
        let result = self.port()?.read(buffer);
        self.check(result)
    }

    pub fn bytes_to_read(&self) -> Option<u32> {
        self.port.as_ref().and_then(|p| p.bytes_to_read().ok())
    }

    fn port(&mut self) -> io::Result<&mut Box<dyn SerialPort>> {
        if self.port.is_none()
            && self
                .last_attempt
                .is_none_or(|t| t.elapsed() >= RECONNECT_PERIOD)
        {
            self.reconnect();
        }
        self.port
            .as_mut()
            .ok_or_else(|| io::Error::from(io::ErrorKind::NotConnected))
    }

    fn reconnect(&mut self) {
        self.last_attempt = Some(Instant::now());
        match self.config.open() {
            Ok((name, port)) => {
                eprintln!("USB {} connected on {name}", self.label());
                self.port = Some(port);
                self.last_error = None;
            }
            Err(e) => {
                let error = e.to_string();
                if self.last_error.as_ref() != Some(&error) {
                    eprintln!("USB {} unavailable: {error}", self.label());
                    self.last_error = Some(error);
                }
            }
        }
    }

    fn check<T>(&mut self, result: io::Result<T>) -> io::Result<T> {
        if let Err(e) = &result {
            let transient = matches!(
                e.kind(),
                io::ErrorKind::TimedOut | io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted
            );
            if !transient && self.port.take().is_some() {
                eprintln!("USB {} disconnected: {e}", self.label());
            }
        }
        result
    }

    fn label(&self) -> String {
        format!(
            "{:04x}:{:04x}",
            self.config.target_vid, self.config.target_pid
        )
    }
}

impl SerialChannel for UsbPort {
    type Error = io::Error;

    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error> {
        let result = self.port()?.write_all(bytes);
        self.check(result)
    }

    fn read(&mut self, buffer: &mut [u8]) -> Result<usize, Self::Error> {
        let result = self.port()?.read_exact(buffer);
        self.check(result).map(|()| buffer.len())
    }

    fn clear(&mut self) -> Result<(), Self::Error> {
        let clear_buffer = self.config.clear_buffer;
        let result = self.port()?.clear(clear_buffer).map_err(io::Error::from);
        self.check(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn adapter(port: &str) -> Adapter {
        Adapter {
            port_name: port.to_string(),
            serial: Some("5A46084034".to_string()),
        }
    }

    #[test]
    fn one_arm_on_macos_is_one_adapter_not_its_cu_and_tty_twins() {
        let listed = vec![
            adapter("/dev/cu.usbmodem5A460840341"),
            adapter("/dev/tty.usbmodem5A460840341"),
        ];
        assert_eq!(
            without_dial_in_twins(listed),
            vec![adapter("/dev/cu.usbmodem5A460840341")]
        );
    }

    #[test]
    fn ports_without_a_twin_are_kept() {
        let listed = vec![
            adapter("/dev/ttyACM0"),
            adapter("/dev/tty.usbmodem1"),
            adapter("COM5"),
        ];
        assert_eq!(without_dial_in_twins(listed.clone()), listed);
    }
}
