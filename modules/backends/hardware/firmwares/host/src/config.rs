use firmware_core::joint::*;
use firmware_core::robot::Robot;

use feetech::feetech::{FeetechBusConfig, FeetechBusDriver, FeetechServoConfig, PositionGains};
use security::limits::PositionLimitGuard;
use security::thermal::{ThermalGuard, ThermalLimit};
use serial::SerialChannel;
use telemetry::loop_timer::LoopTimer;

use crate::resources::Resources;
use host::usb_port::UsbPort;

use core::f32::consts::{PI, TAU};
use std::io::Write;
use std::sync::OnceLock;
use std::time::Instant;

pub const JOINTS: usize = 6;

pub const TICK_PERIOD_US: u32 = 10_000;
pub const TIMING_WINDOW_TICKS: u32 = 1_000;

pub type LucyRobot = Robot<JOINTS, (ThermalGuard<JOINTS>, PositionLimitGuard<JOINTS>)>;

pub const JOINTS_CONFIG: [CommandConfig; JOINTS] = [
    CommandConfig {
        default: PI,
        limit_min: 0.0,
        limit_max: TAU,
    },
    CommandConfig {
        default: PI,
        limit_min: 0.0,
        limit_max: TAU,
    },
    CommandConfig {
        default: PI,
        limit_min: 0.0,
        limit_max: TAU,
    },
    CommandConfig {
        default: PI,
        limit_min: 0.0,
        limit_max: TAU,
    },
    CommandConfig {
        default: PI,
        limit_min: 0.0,
        limit_max: TAU,
    },
    CommandConfig {
        default: PI,
        limit_min: 0.0,
        limit_max: TAU,
    },
];

pub const FEETECH_0: FeetechBusConfig<6> = FeetechBusConfig {
    servos: [
        FeetechServoConfig {
            id: 1,
            amplitude: TAU,
            min_pulse: 0,
            max_pulse: 4096,
            torque: 2.94,
            gear_ratio: 1.0,
            stall_current: 2.7,
            no_load_current: 0.18,
            current_lsb: 0.0065,
        },
        FeetechServoConfig {
            id: 2,
            amplitude: TAU,
            min_pulse: 0,
            max_pulse: 4096,
            torque: 2.94,
            gear_ratio: 1.0,
            stall_current: 2.7,
            no_load_current: 0.18,
            current_lsb: 0.0065,
        },
        FeetechServoConfig {
            id: 3,
            amplitude: TAU,
            min_pulse: 0,
            max_pulse: 4096,
            torque: 2.94,
            gear_ratio: 1.0,
            stall_current: 2.7,
            no_load_current: 0.18,
            current_lsb: 0.0065,
        },
        FeetechServoConfig {
            id: 4,
            amplitude: TAU,
            min_pulse: 0,
            max_pulse: 4096,
            torque: 2.94,
            gear_ratio: 1.0,
            stall_current: 2.7,
            no_load_current: 0.18,
            current_lsb: 0.0065,
        },
        FeetechServoConfig {
            id: 5,
            amplitude: TAU,
            min_pulse: 0,
            max_pulse: 4096,
            torque: 2.94,
            gear_ratio: 1.0,
            stall_current: 2.7,
            no_load_current: 0.18,
            current_lsb: 0.0065,
        },
        FeetechServoConfig {
            id: 6,
            amplitude: TAU,
            min_pulse: 0,
            max_pulse: 4096,
            torque: 2.94,
            gear_ratio: 1.0,
            stall_current: 2.7,
            no_load_current: 0.18,
            current_lsb: 0.0065,
        },
    ],
};

pub const THERMAL_LIMITS: [ThermalLimit; JOINTS] = [ThermalLimit::new(65.0, 55.0); JOINTS];

/// The VID/PID/baud rate of the USB-to-serial adapter this robot ships with.
pub const USB_VID: u16 = 0x1a86;
pub const USB_PID: u16 = 0x55d3;
pub const USB_BAUD_RATE: u32 = 1_000_000;

pub fn get_robot() -> LucyRobot {
    Robot::new(
        &JOINTS_CONFIG,
        (
            ThermalGuard::new(&THERMAL_LIMITS),
            PositionLimitGuard::new(&JOINTS_CONFIG),
        ),
    )
}

pub struct Telemetry {
    pub last_seen: [Option<Instant>; 6],
    pub loop_timer: LoopTimer,
}

impl Default for Telemetry {
    fn default() -> Self {
        Self {
            last_seen: [None; 6],
            loop_timer: LoopTimer::new(TICK_PERIOD_US, TIMING_WINDOW_TICKS),
        }
    }
}

pub fn robot_tick(
    tick: u64,
    robot: &mut LucyRobot,
    driver: &mut FeetechBusDriver<UsbPort, 6>,
    resources: &mut Resources,
    telemetry: &mut Telemetry,
) {
    let Some(usb) = resources.usb0.as_mut() else {
        return;
    };
    let seen = update_servos(tick, robot, driver, usb);
    let now = Instant::now();
    for (last, seen) in telemetry.last_seen.iter_mut().zip(seen) {
        if seen {
            *last = Some(now);
        }
    }
}

fn update_servos<S: SerialChannel>(
    tick: u64,
    robot: &mut LucyRobot,
    driver: &mut FeetechBusDriver<S, 6>,
    bus: &mut S,
) -> [bool; 6] {
    robot.tick(|command, state| {
        let mut seen = [false; 6];
        let _ = driver.update_tracked(tick, bus, &mut command[0..6], &mut state[0..6], &mut seen);
        seen
    })
}

pub fn robot_release(resources: &mut Resources) {
    let Some(usb) = resources.usb0.as_mut() else {
        return;
    };
    let mut driver = driver();
    let mut ok = false;
    for _ in 0..2 {
        ok |= driver.set_torque(usb, &[Command::default(); 6]).is_ok();
    }
    if !ok {
        let _ = writeln!(
            std::io::stderr(),
            "Warning: torque off failed, the servos may still hold"
        );
    }
}

const EEPROM_WRITE_DELAY: std::time::Duration = std::time::Duration::from_millis(20);

pub fn set_position_gains(resources: &mut Resources) -> bool {
    let Some(usb) = resources.usb0.as_mut() else {
        return false;
    };
    let sleep = &mut || std::thread::sleep(EEPROM_WRITE_DELAY);
    let sent = driver()
        .set_position_gains(usb, PositionGains::SO101, sleep)
        .is_ok();
    if !sent {
        let _ = writeln!(
            std::io::stderr(),
            "Warning: position gains not sent, retrying"
        );
    }
    sent
}

static FITTED_SERVOS: OnceLock<FeetechBusConfig<6>> = OnceLock::new();

pub fn fit_servos(bus: FeetechBusConfig<6>) {
    let _ = FITTED_SERVOS.set(bus);
}

pub(crate) fn driver() -> FeetechBusDriver<UsbPort, 6> {
    FeetechBusDriver::new(FITTED_SERVOS.get_or_init(|| FEETECH_0))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::VecDeque;

    const SYNC_READ: u8 = 0x82;
    const REG_PRESENT_VOLTAGE: u8 = 0x3E;

    struct FakeServos {
        powered: bool,
        unplugged: Option<u8>,
        replies: VecDeque<u8>,
    }

    impl SerialChannel for FakeServos {
        type Error = ();

        fn write(&mut self, frame: &[u8]) -> Result<(), ()> {
            if !self.powered || frame[4] != SYNC_READ {
                return Ok(());
            }
            let (register, length) = (frame[5], frame[6]);
            let value = if register == REG_PRESENT_VOLTAGE {
                122
            } else {
                0
            };
            let ids = &frame[7..frame.len() - 1];
            for &id in ids.iter().filter(|&&id| Some(id) != self.unplugged) {
                let mut body = vec![id, length + 2, 0];
                body.extend(vec![value; length as usize]);
                let sum = body.iter().fold(0u8, |sum, byte| sum.wrapping_add(*byte));
                self.replies.extend([0xFF, 0xFF]);
                self.replies.extend(body);
                self.replies.push_back(!sum);
            }
            Ok(())
        }

        fn read(&mut self, buffer: &mut [u8]) -> Result<usize, ()> {
            for byte in buffer.iter_mut() {
                *byte = self.replies.pop_front().ok_or(())?;
            }
            Ok(buffer.len())
        }

        fn clear(&mut self) -> Result<(), ()> {
            self.replies.clear();
            Ok(())
        }
    }

    #[test]
    fn servos_that_lose_their_supply_read_zero_volts_after_two_voltage_reads() {
        let mut robot = get_robot();
        let mut driver = FeetechBusDriver::new(&FEETECH_0);
        let mut bus = FakeServos {
            powered: true,
            unplugged: None,
            replies: VecDeque::new(),
        };
        let mut volts_after = |ticks: std::ops::Range<u64>, powered| {
            bus.powered = powered;
            for tick in ticks {
                update_servos(tick, &mut robot, &mut driver, &mut bus);
            }
            robot.states().iter().map(|s| s.voltage).collect::<Vec<_>>()
        };

        assert_eq!(volts_after(0..10, true), [12.2; JOINTS]);
        assert_eq!(volts_after(10..20, false), [12.2; JOINTS]);
        assert_eq!(volts_after(20..30, false), [0.0; JOINTS]);
    }

    #[test]
    fn a_servo_has_no_position_until_it_answers() {
        let mut robot = get_robot();
        let mut driver = FeetechBusDriver::new(&FEETECH_0);
        let mut bus = FakeServos {
            powered: true,
            unplugged: None,
            replies: VecDeque::new(),
        };
        let mut positions_known_at = |tick, unplugged| {
            bus.unplugged = unplugged;
            update_servos(tick, &mut robot, &mut driver, &mut bus);
            robot.states().map(|s| s.position.is_finite())
        };

        assert_eq!(
            positions_known_at(0, Some(4)),
            [true, true, true, false, true, true]
        );
        assert_eq!(positions_known_at(1, None), [true; JOINTS]);
    }
}
