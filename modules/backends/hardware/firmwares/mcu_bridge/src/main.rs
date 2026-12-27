use std::path::{Path, PathBuf};
use std::sync::atomic::Ordering;
use std::time::{Duration, Instant};

use communication::{
    Body, Error as FrameError, Frame, FrameDecoder, JointCommands, JointStates, encode, frame_len,
};
use firmware_core::data::SharedTable;
use firmware_core::joint::TorqueStatus;
use host::bridge_link::{BridgeLink, CHECK_PERIOD, Commands, Event};
use host::shm::{ShmLink, node_name};
use host::signal::{install_stop_handler, stop_requested};
use host::usb_port::{ClearBuffer, UsbPort, UsbPortConfig};
use serial::SerialChannel;

mod link_file;
mod pico_diagnosis;
use link_file::LinkFile;

/// Must match `JOINTS` in `firmwares/rp2040/src/config.rs`.
const RP2040_JOINTS: usize = 6;

const REPLY_TIMEOUT: Duration = Duration::from_millis(60);
const LINK_TIMEOUT: Duration = Duration::from_millis(200);

#[derive(Clone, Copy, PartialEq)]
enum Board {
    Rp2040,
    Mega,
}

impl Board {
    fn port_config(self, serial: Option<&str>) -> UsbPortConfig {
        let (vid, pid) = match self {
            Board::Rp2040 => (0x2e8a, 0x0003),
            Board::Mega => (0x2341, 0x0042),
        };
        UsbPortConfig::new(vid, pid, 1_000_000)
            .with_clear_buffer(ClearBuffer::All)
            .with_serial_number(serial.map(str::to_string))
    }
}

enum ReplyError {
    Timeout,
    Io(std::io::Error),
    Corrupt(FrameError),
}

impl std::fmt::Display for ReplyError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            ReplyError::Timeout => write!(f, "no reply within {REPLY_TIMEOUT:?}"),
            ReplyError::Io(e) => write!(f, "io error ({:?}): {e}", e.kind()),
            ReplyError::Corrupt(e) => write!(
                f,
                "corrupt frame ({e}); reflash the board if its firmware is older than this mcu_bridge"
            ),
        }
    }
}

/// The first `joints` joints of a command BridgeLink copied out of the segment (it
/// handles the seqlock and keeps torque off until rearmed).
fn take_commands<const N: usize>(from: &Commands, joints: usize) -> JointCommands<N> {
    let n = joints.min(from.positions.len()).min(N);
    let mut commands = JointCommands::<N>::default();
    commands.positions[..n].copy_from_slice(&from.positions[..n]);
    commands.velocities[..n].copy_from_slice(&from.velocities[..n]);
    commands.accelerations[..n].copy_from_slice(&from.accelerations[..n]);
    for (i, enabled) in commands.torque_enabled[..n].iter_mut().enumerate() {
        *enabled = from.torque(i) == TorqueStatus::Enabled;
    }
    commands
}

/// The controller is gone: the next frames carry torque off, at the last goals.
fn drop_torque<const N: usize>(commands: &mut JointCommands<N>) {
    commands.torque_enabled = [false; N];
}

fn write_states<const N: usize>(shm: &mut SharedTable, n: usize, states: &JointStates<N>) {
    shm.header().state_seq.fetch_add(1, Ordering::SeqCst);
    shm.hw_positions_mut()[..n].copy_from_slice(&states.positions[..n]);
    shm.hw_temperatures_mut()[..n].copy_from_slice(&states.temperatures[..n]);
    shm.hw_efforts_mut()[..n].copy_from_slice(&states.efforts[..n]);
    shm.hw_currents_mut()[..n].copy_from_slice(&states.currents[..n]);
    shm.hw_loads_mut()[..n].copy_from_slice(&states.loads[..n]);
    shm.header().state_seq.fetch_add(1, Ordering::SeqCst);
}

fn wait_reply<const N: usize>(
    port: &mut UsbPort,
    decoder: &mut FrameDecoder<'_, N>,
    seq: u32,
) -> Result<JointStates<N>, ReplyError> {
    let deadline = Instant::now() + REPLY_TIMEOUT;
    let mut buf = [0u8; 256];
    let mut corrupt = None;
    while Instant::now() < deadline {
        let count = match port.read_available(&mut buf) {
            Ok(count) => count,
            Err(e) if e.kind() == std::io::ErrorKind::TimedOut => continue,
            Err(e) => return Err(ReplyError::Io(e)),
        };
        for &byte in &buf[..count] {
            match decoder.push_byte(byte) {
                Some(Ok(Frame {
                    seq: s,
                    body: Body::State(states),
                    ..
                })) if s == seq => return Ok(states),
                Some(Ok(_)) | None => {}
                Some(Err(e)) => corrupt = Some(e),
            }
        }
    }
    Err(corrupt.map_or(ReplyError::Timeout, ReplyError::Corrupt))
}

fn usb_serial() -> Option<String> {
    std::env::args()
        .nth(2)
        .or_else(|| std::env::var("LUCY_USB_SERIAL").ok())
        .filter(|s| !s.is_empty())
}

fn parse_pca_addresses(arg: &str) -> Vec<u8> {
    arg.split(',')
        .filter_map(|a| {
            let a = a.trim();
            a.strip_prefix("0x")
                .map_or_else(|| a.parse().ok(), |h| u8::from_str_radix(h, 16).ok())
        })
        .collect()
}

/// Slot is `0x100 | missing bits`
fn pca_changes(addresses: &[u8], slot: f32, last: &mut Option<u8>) -> Vec<String> {
    let value = slot as u16;
    if addresses.is_empty() || value & 0x100 == 0 {
        return Vec::new();
    }
    let missing = value as u8;
    let lines = addresses
        .iter()
        .enumerate()
        .filter(|&(i, _)| last.is_none_or(|m| (m ^ missing) & (1 << i) != 0))
        .map(|(i, address)| {
            if missing & (1 << i) != 0 {
                format!("PCA9685 {address:#04x} not answering: its servos can't move")
            } else {
                format!("PCA9685 {address:#04x} answering")
            }
        })
        .collect();
    *last = Some(missing);
    lines
}

const SILENT_AFTER: Duration = Duration::from_secs(3);

const RETRY: Duration = Duration::from_secs(1);

const BOOTLOADER_TIMEOUT: Duration = Duration::from_millis(1500);

const MEGA_RESET: Duration = Duration::from_secs(2);

/// Held by flashers while avrdude owns the port
fn flash_lock(serial: Option<&str>) -> Option<PathBuf> {
    serial.map(|s| PathBuf::from(format!("/tmp/.lucy_mcu_flashing_{s}")))
}

fn connect(serial: Option<&str>, lock: Option<&Path>) -> Option<(UsbPort, Board)> {
    let label = serial.unwrap_or("(first found)");
    let mut said = None;
    while !stop_requested() {
        let state = if lock.is_some_and(|l| l.exists()) {
            "is being flashed".to_string()
        } else {
            match [Board::Rp2040, Board::Mega]
                .into_iter()
                .find(|b| b.port_config(serial).present())
            {
                Some(board) => {
                    println!("Board {label} found");
                    let mut port = UsbPort::new(board.port_config(serial));
                    // Opening resets the Mega: wait out its bootloader
                    if board == Board::Mega && port.connected() {
                        std::thread::sleep(MEGA_RESET);
                        let _ = port.clear();
                    }
                    return Some((port, board));
                }
                None => pico_diagnosis::not_found_reason(serial.unwrap_or_default()),
            }
        };
        if said.as_deref() != Some(state.as_str()) {
            println!("Board {label} {state}, waiting");
            said = Some(state);
        }
        std::thread::sleep(RETRY);
    }
    None
}

/// Steps `link` until it attaches; `None` on stop.
fn wait_attach(link: &mut BridgeLink) -> Option<usize> {
    while !stop_requested() {
        link.step(Instant::now(), |_| {});
        if let Some(shm) = link.attached() {
            return Some(shm.max_actuators());
        }
        std::thread::sleep(CHECK_PERIOD);
    }
    None
}

fn main() {
    install_stop_handler();

    let node = node_name();
    let mut link = BridgeLink::new(ShmLink::new(&node), Instant::now());
    let Some(max_actuators) = wait_attach(&mut link) else {
        return;
    };
    // connect() cannot step the link: let go of the segment until run() attaches again.
    link.release();

    let serial = usb_serial();
    let lock = flash_lock(serial.as_deref());
    let Some((port, board)) = connect(serial.as_deref(), lock.as_deref()) else {
        return;
    };

    // shortcut: assumes virtual_pins are 0..joints-1
    let width = match board {
        Board::Rp2040 => RP2040_JOINTS,
        Board::Mega => max_actuators + 1,
    };
    macro_rules! dispatch {
        ($($w:literal)*) => {
            match width {
                $($w => run::<$w>(link, max_actuators, port, board, serial, lock, LinkFile::for_node(&node)),)*
                w => panic!("no link for {w} slots (shm declares {max_actuators} joints)"),
            }
        };
    }
    dispatch!(1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33);
}

fn run<const N: usize>(
    mut link: BridgeLink,
    n: usize,
    mut port: UsbPort,
    board: Board,
    serial: Option<String>,
    lock: Option<PathBuf>,
    mut link_file: LinkFile,
) {
    let joints = if board == Board::Mega {
        N - 1
    } else {
        N.min(n)
    };
    if joints != n {
        eprintln!(
            "Warning: shm declares {n} joints but the link carries {joints}; only the first {joints} are forwarded"
        );
    }

    let mut rx_buf = vec![0u8; frame_len(N)];
    let mut decoder = FrameDecoder::<N>::new(&mut rx_buf);
    let mut frame = vec![0u8; frame_len(N)];
    let mut seq: u32 = 0;

    // 20 Hz looks stepped
    let period = Duration::from_millis(25);
    let mut next_tick = Instant::now();
    let mut last_reply: Option<Instant> = None;

    let mut problems = ProblemLog::new();
    let pcas = parse_pca_addresses(&std::env::args().nth(3).unwrap_or_default());
    let mut pcas_missing = None;
    let label = serial.clone().unwrap_or_default();
    let mut last_answer = Instant::now();
    let mut answering = None;
    let mut commands = JointCommands::<N>::default();
    while !stop_requested() {
        if lock.as_deref().is_some_and(|l| l.exists()) {
            println!("Board {label} is being flashed: releasing the port");
            drop(port);
            // connect() cannot step the link: let go of the segment meanwhile.
            link.release();
            port = match connect(serial.as_deref(), lock.as_deref()) {
                Some((port, _)) => port,
                None => break,
            };
            // The board was reset: no torque until the controller sends torque off.
            drop_torque(&mut commands);
            decoder.reset();
            answering = None;
            last_reply = None;
            next_tick = Instant::now();
            last_answer = next_tick;
        }
        next_tick += period;
        seq = seq.wrapping_add(1);

        // A segment read never blocks: a command overlapped by a write waits for the next
        // tick, and a command_seq left odd by a crash silences the controller.
        match link.step(Instant::now(), |c| commands = take_commands(c, joints)) {
            Some(Event::Silenced) => {
                drop_torque(&mut commands);
                eprintln!(
                    "Warning: ros2_control stopped writing to {}: torque off until rearmed, heartbeat paused",
                    link.name()
                );
            }
            Some(Event::Detached) => {
                drop_torque(&mut commands);
                eprintln!(
                    "Warning: left shared memory {} (removed, replaced or silent): torque off",
                    link.name()
                );
            }
            Some(Event::Resumed) => println!(
                "ros2_control writes to {}: torque comes back after a torque-off command",
                link.name()
            ),
            Some(Event::Attached) | None => {}
        }
        let len = encode(&Frame::new(seq, Body::Command(commands)), &mut frame)
            .expect("frame buffer is frame_len(N)");

        match port.write(&frame[..len]) {
            Ok(()) => match wait_reply(&mut port, &mut decoder, seq) {
                Ok(states) => {
                    if let Some(shm) = link.serving() {
                        let n = joints.min(shm.max_actuators());
                        write_states(shm, n, &states);
                    }
                    link_file.record();
                    last_answer = Instant::now();
                    last_reply = Some(last_answer);
                    if answering != Some(true) {
                        answering = Some(true);
                        println!("Board {label} answering");
                    }
                    if board == Board::Mega {
                        for line in pca_changes(&pcas, states.positions[N - 1], &mut pcas_missing) {
                            println!("{line}");
                        }
                    }
                }
                Err(e) if port.connected() => {
                    let backlog = port.bytes_to_read();
                    let kind = match e {
                        ReplyError::Corrupt(_) => Problem::Crc,
                        ReplyError::Timeout | ReplyError::Io(_) => Problem::ReadIo,
                    };
                    problems.record(kind, || format!(
                        "Failed to read states frame from MCU: {e} (rx backlog: {backlog:?}), dropping"
                    ));
                }
                Err(_) => {}
            },
            Err(e) if port.connected() => {
                problems.record(Problem::Write, || {
                    format!("Failed to write commands over serial port: {e}, dropping tick")
                });
            }
            Err(_) => {}
        }

        let linked = port.connected() && last_reply.is_some_and(|t| t.elapsed() < LINK_TIMEOUT);
        link.serve(linked);

        let now = Instant::now();
        if answering != Some(false) && now - last_answer > SILENT_AFTER {
            answering = Some(false);
            println!("Board {label} not answering");
            if board == Board::Mega {
                // The board resets into its bootloader: let go of the segment meanwhile,
                // and no torque until the controller sends torque off.
                link.release();
                drop_torque(&mut commands);
                std::thread::sleep(BOOTLOADER_TIMEOUT);
                next_tick = Instant::now();
                continue;
            }
        }
        if now < next_tick {
            std::thread::sleep(next_tick - now);
        } else {
            let late = now - next_tick;
            if late > period {
                problems.record(Problem::Late, || {
                    format!("Warning: tick took longer than expected {late:?}")
                });
            }
            next_tick = now;
        }
        problems.flush();
    }

    link.release();
}

#[derive(Clone, Copy)]
enum Problem {
    Crc,
    ReadIo,
    Write,
    Late,
}

const PROBLEM_NAMES: [&str; 4] = [
    "corrupt states frames",
    "states frames lost (timeout or io)",
    "command writes failed",
    "stalled ticks (over a whole period late)",
];
const SUMMARY_PERIOD: Duration = Duration::from_secs(10);

struct ProblemLog {
    counts: [u32; 4],
    reported: [bool; 4],
    since: std::time::Instant,
}

impl ProblemLog {
    fn new() -> Self {
        Self {
            counts: [0; 4],
            reported: [false; 4],
            since: std::time::Instant::now(),
        }
    }

    fn record(&mut self, problem: Problem, detail: impl FnOnce() -> String) {
        let i = problem as usize;
        if self.reported[i] {
            self.counts[i] += 1;
        } else {
            self.reported[i] = true;
            eprintln!(
                "{} (repeats are summed up every {}s)",
                detail(),
                SUMMARY_PERIOD.as_secs()
            );
        }
    }

    fn flush(&mut self) {
        if self.since.elapsed() < SUMMARY_PERIOD {
            return;
        }
        let parts: Vec<String> = PROBLEM_NAMES
            .iter()
            .zip(self.counts)
            .filter(|(_, n)| *n > 0)
            .map(|(name, n)| format!("{n} {name}"))
            .collect();
        if !parts.is_empty() {
            eprintln!("Last {}s: {}", SUMMARY_PERIOD.as_secs(), parts.join(", "));
        }
        self.reported = self.counts.map(|n| n > 0);
        self.counts = [0; 4];
        self.since = std::time::Instant::now();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use firmware_core::data::ShmHeader;

    #[test]
    fn shm_round_trip_forwards_only_the_linked_joints() {
        let n = 3;
        let mut mem = vec![0u64; ShmHeader::size_for(n).div_ceil(8)];
        let base = mem.as_mut_ptr() as *mut u8;
        unsafe { (*(base as *mut ShmHeader)).max_actuators = n as u32 };
        let mut shm = unsafe { SharedTable::from_raw(base, mem.len() * 8) }.unwrap();
        let payload = unsafe { std::slice::from_raw_parts_mut(base.add(144) as *mut f32, 5 * n) };
        payload[..n].copy_from_slice(&[1.0, 2.0, 3.0]);
        payload[3 * n..4 * n].copy_from_slice(&[1.0, 0.0, 1.0]);

        let copy = Commands {
            positions: shm.hw_commands().to_vec(),
            velocities: shm.hw_velocities().to_vec(),
            accelerations: shm.hw_accelerations().to_vec(),
            torque_enabled: shm.hw_torque_enabled().to_vec(),
        };
        let commands = take_commands::<3>(&copy, 2);
        assert_eq!(commands.positions, [1.0, 2.0, 0.0]);
        assert_eq!(commands.torque_enabled, [true, false, false]);

        let states = JointStates {
            positions: [f32::NAN, 5.0, 256.0],
            temperatures: [41.0, 42.0, 43.0],
            efforts: [0.1, 0.2, 0.3],
            currents: [1.0, 2.0, 3.0],
            loads: [-1.0, -2.0, -3.0],
        };
        write_states(&mut shm, 2, &states);
        assert!(shm.hw_positions()[0].is_nan());
        assert_eq!(&shm.hw_positions()[1..], [5.0, 0.0]);
        assert_eq!(shm.hw_temperatures(), [41.0, 42.0, 0.0]);
        assert_eq!(shm.hw_efforts(), [0.1, 0.2, 0.0]);
        assert_eq!(shm.hw_currents(), [1.0, 2.0, 0.0]);
        assert_eq!(shm.hw_loads(), [-1.0, -2.0, 0.0]);
        assert_eq!(shm.header().state_seq.load(Ordering::SeqCst), 2);
    }

    #[test]
    fn a_segment_with_fewer_joints_than_the_link_fills_what_it_has() {
        let copy = Commands {
            positions: vec![1.0],
            velocities: vec![2.0],
            accelerations: vec![3.0],
            torque_enabled: vec![f32::NAN],
        };
        let commands = take_commands::<3>(&copy, 3);
        assert_eq!(commands.positions, [1.0, 0.0, 0.0]);
        assert_eq!(commands.torque_enabled, [false; 3], "NaN is torque off");
    }

    #[test]
    fn a_lost_controller_sends_torque_off_at_the_last_goals() {
        let mut commands = JointCommands::<2> {
            positions: [0.5, -0.5],
            torque_enabled: [true, true],
            ..JointCommands::default()
        };
        drop_torque(&mut commands);
        assert_eq!(commands.positions, [0.5, -0.5]);
        assert_eq!(commands.torque_enabled, [false, false]);
    }

    #[test]
    fn pca_addresses_parse_hex_and_decimal() {
        assert_eq!(parse_pca_addresses("0x41,64"), vec![0x41, 0x40]);
        assert!(parse_pca_addresses("").is_empty());
    }

    #[test]
    fn pca_changes_print_once_then_on_change() {
        let pcas = [0x41, 0x40];
        let mut last = None;
        assert!(pca_changes(&pcas, 0.0, &mut last).is_empty());
        assert_eq!(
            pca_changes(&pcas, (0x100 | 0b10) as f32, &mut last),
            [
                "PCA9685 0x41 answering",
                "PCA9685 0x40 not answering: its servos can't move"
            ]
        );
        assert!(pca_changes(&pcas, (0x100 | 0b10) as f32, &mut last).is_empty());
        assert_eq!(
            pca_changes(&pcas, 0x100 as f32, &mut last),
            ["PCA9685 0x40 answering"]
        );
    }
}
