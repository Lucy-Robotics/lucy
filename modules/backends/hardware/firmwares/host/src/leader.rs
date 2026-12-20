//! Reads a teleoperation leader arm, never drives it. Answers one JSON line per request line:
//! a pose is never older than its request, and the process ends with the node that asks.

use std::io::{self, BufRead, Write};

use feetech::feetech::{FeetechBusDriver, HomingRecord};
use firmware_core::joint::Command;
use serial::SerialChannel;

use crate::config::{FEETECH_0, JOINTS, driver};
use crate::usb_port::lucy_usb_config;
use host::usb_port::UsbPort;

const HOMING_READ_TRIES: usize = 3;

pub fn requested() -> Option<String> {
    let mut args = std::env::args().skip(1);
    (args.next().as_deref() == Some("--leader")).then(|| args.next().unwrap_or_default())
}

pub fn run(serial: String) -> io::Result<()> {
    if serial.is_empty() {
        return Err(io::Error::other(
            "--leader needs the USB serial of the leader arm",
        ));
    }
    let mut port = UsbPort::new(lucy_usb_config().with_serial_number(Some(serial)));
    if !port.connected() {
        return Err(io::ErrorKind::NotConnected.into());
    }
    let mut driver = driver();
    driver
        .set_torque(&mut port, &[Command::default(); JOINTS])
        .map_err(|_| io::Error::other("cannot turn the leader's torque off"))?;
    let mut stdout = io::stdout().lock();
    for request in io::stdin().lock().lines() {
        writeln!(stdout, "{}", answer(&request?, &mut driver, &mut port))?;
        stdout.flush()?;
    }
    Ok(())
}

fn answer<S: SerialChannel>(
    request: &str,
    driver: &mut FeetechBusDriver<S, JOINTS>,
    bus: &mut S,
) -> String {
    let ids = FEETECH_0.servos.iter().map(|servo| servo.id);
    let values: Vec<String> = match request {
        "ticks" => ids
            .zip(driver.read_ticks(bus).unwrap_or_default())
            .filter_map(|(id, ticks)| ticks.map(|ticks| format!("\"{id}\":{ticks}")))
            .collect(),
        "calibration" => ids
            .zip(stored(driver, bus).into_iter().flatten())
            .map(|(id, r)| {
                format!(
                    "\"{id}\":[{},{},{}]",
                    r.homing_offset, r.min_limit, r.max_limit
                )
            })
            .collect(),
        _ => Vec::new(),
    };
    format!("{{{}}}", values.join(","))
}

fn stored<S: SerialChannel>(
    driver: &mut FeetechBusDriver<S, JOINTS>,
    bus: &mut S,
) -> Option<[HomingRecord; JOINTS]> {
    (0..HOMING_READ_TRIES).find_map(|_| driver.read_homing(bus).ok())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::VecDeque;

    struct Bus(VecDeque<u8>);

    impl SerialChannel for Bus {
        type Error = ();

        fn write(&mut self, _: &[u8]) -> Result<(), ()> {
            Ok(())
        }

        fn read(&mut self, buffer: &mut [u8]) -> Result<usize, ()> {
            for slot in buffer.iter_mut() {
                *slot = self.0.pop_front().ok_or(())?;
            }
            Ok(buffer.len())
        }

        fn clear(&mut self) -> Result<(), ()> {
            Ok(())
        }
    }

    fn reply(id: u8, error: u8, params: &[u8]) -> Vec<u8> {
        let mut body = vec![id, params.len() as u8 + 2, error];
        body.extend(params);
        let sum = body.iter().fold(0u8, |sum, b| sum.wrapping_add(*b));
        [vec![0xFF, 0xFF], body, vec![!sum]].concat()
    }

    fn ask(request: &str, replies: Vec<Vec<u8>>) -> String {
        let mut driver = FeetechBusDriver::new(&FEETECH_0);
        answer(request, &mut driver, &mut Bus(replies.concat().into()))
    }

    #[test]
    fn ticks_leave_out_a_failing_angle_sensor_and_a_silent_servo() {
        let replies = vec![
            reply(1, 0, &[0x00, 0x08, 0, 0]),
            reply(2, 0x02, &[0x00, 0x08, 0, 0]),
            reply(3, 0x20, &[0x05, 0x80, 0, 0]),
        ];
        assert_eq!(ask("ticks", replies), r#"{"1":2048,"3":-5}"#);
    }

    #[test]
    fn calibration_gives_offset_and_range_of_each_servo() {
        let register = |value: u16| (1..=6).map(move |id| reply(id, 0, &value.to_le_bytes()));
        let replies = register(0x0803)
            .chain(register(700))
            .chain(register(3340))
            .collect();
        let answer = ask("calibration", replies);
        assert!(answer.starts_with(r#"{"1":[-3,700,3340],"#), "{answer}");
        assert!(answer.ends_with(r#""6":[-3,700,3340]}"#), "{answer}");
    }

    #[test]
    fn an_unread_calibration_is_empty_not_factory_values() {
        assert_eq!(ask("calibration", vec![]), "{}");
    }
}
