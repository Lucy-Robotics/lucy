use firmware_core::joint::*;
use firmware_core::robot::Robot;

use feetech::feetech::{FeetechBusConfig, FeetechBusDriver, FeetechServoConfig, PositionGains};
use security::limits::PositionLimitGuard;
use security::thermal::{ThermalGuard, ThermalLimit};
use telemetry::loop_timer::LoopTimer;

use crate::resources::Resources;
use host::usb_port::UsbPort;

use core::f32::consts::{PI, TAU};
use std::io::Write;
use std::time::Instant;

pub const JOINTS: usize = 6;

pub const TICK_PERIOD_US: u32 = 10_000;

/// The controllers' period, from LUCY_CONTROL_RATE_HZ when the supervisor sets it.
pub fn tick_period_us(rate_hz: Option<&str>) -> u32 {
    match rate_hz.and_then(|hz| hz.parse().ok()) {
        Some(hz @ 1..=1000) => 1_000_000 / hz,
        _ => TICK_PERIOD_US,
    }
}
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
    resources: &mut Resources,
    telemetry: &mut Telemetry,
) {
    let Some(usb) = resources.usb0.as_mut() else {
        return;
    };
    let seen = robot.tick(|command, state| {
        let mut seen = [false; 6];
        let _ = driver().update_tracked(tick, usb, &mut command[0..6], &mut state[0..6], &mut seen);
        seen
    });
    let now = Instant::now();
    for (last, seen) in telemetry.last_seen.iter_mut().zip(seen) {
        if seen {
            *last = Some(now);
        }
    }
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

pub(crate) fn driver() -> FeetechBusDriver<UsbPort, 6> {
    FeetechBusDriver::new(&FEETECH_0)
}

#[cfg(test)]
mod tick_period_tests {
    use super::{TICK_PERIOD_US, tick_period_us};

    #[test]
    fn the_loop_turns_at_the_controllers_rate_or_at_its_own_without_a_valid_one() {
        assert_eq!(tick_period_us(Some("60")), 16_666);
        for rate in [None, Some(""), Some("0"), Some("fast"), Some("5000")] {
            assert_eq!(tick_period_us(rate), TICK_PERIOD_US);
        }
    }
}
