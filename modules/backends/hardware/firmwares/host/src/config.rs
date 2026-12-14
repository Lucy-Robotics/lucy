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
    /// Tick until which the goals are sent with a gentle acceleration, after too much current.
    pub gentle_until: u64,
    /// Last error flags each servo reported, to log only the changes.
    pub status: [u8; 6],
}

impl Default for Telemetry {
    fn default() -> Self {
        Self {
            last_seen: [None; 6],
            gentle_until: 0,
            status: [0; 6],
            loop_timer: LoopTimer::new(TICK_PERIOD_US, TIMING_WINDOW_TICKS),
        }
    }
}

// shortcut: the SO-101's supply budget, here until robot power limits get a home of their own.
const CURRENT_BUDGET_A: f32 = 3.0;
const GENTLE_ACCELERATION: u8 = 30;
const GENTLE_TICKS: u64 = 50;

/// The acceleration to send this tick: gentle for a while once the servos drew over the budget.
fn goal_acceleration(tick: u64, state: &[State], gentle_until: &mut u64) -> u8 {
    let total: f32 = state
        .iter()
        .map(|s| s.current.abs())
        .filter(|a| a.is_finite())
        .sum();
    if total > CURRENT_BUDGET_A {
        if tick >= *gentle_until {
            let _ = writeln!(
                std::io::stderr(),
                "servos draw {total:.1} A, over {CURRENT_BUDGET_A} A: gentle goals"
            );
        }
        *gentle_until = tick + GENTLE_TICKS;
    }
    if tick < *gentle_until {
        GENTLE_ACCELERATION
    } else {
        feetech::feetech::GOAL_ACCELERATION
    }
}

/// Logs a servo's error flags when they change, for finding which servo protects itself when the arm drops.
fn log_status_changes(state: &[State], last: &mut [u8; 6]) {
    for (servo, (s, last)) in state.iter().zip(last.iter_mut()).enumerate() {
        if s.status != *last {
            let _ = writeln!(
                std::io::stderr(),
                "servo {} status {:#04x} -> {:#04x} (bits: 0 voltage, 1 sensor, 2 temperature, 3 current, 4 angle, 5 load), {:.1} V {:.2} A",
                servo + 1,
                *last,
                s.status,
                s.voltage,
                s.current
            );
            *last = s.status;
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
    let gentle_until = &mut telemetry.gentle_until;
    let last_status = &mut telemetry.status;
    let seen = robot.tick(|command, state| {
        let mut seen = [false; 6];
        let mut driver = driver();
        driver.goal_acceleration = goal_acceleration(tick, &state[0..6], gentle_until);
        let _ = driver.update_tracked(tick, usb, &mut command[0..6], &mut state[0..6], &mut seen);
        log_status_changes(&state[0..6], last_status);
        seen
    });
    let now = Instant::now();
    if back_after_outage(&telemetry.last_seen, &seen, now) {
        // Six servos rushing back to their goals at full acceleration trip the supply again.
        telemetry.gentle_until = tick + RECOVERY_TICKS;
        let _ = writeln!(
            std::io::stderr(),
            "servos back after a silence: gentle goals for 1.5 s"
        );
    }
    for (last, seen) in telemetry.last_seen.iter_mut().zip(seen) {
        if seen {
            *last = Some(now);
        }
    }
}

const OUTAGE: std::time::Duration = std::time::Duration::from_millis(200);
const RECOVERY_TICKS: u64 = 150;

/// A servo answers again after a silence: the supply came back, or the servo rebooted.
fn back_after_outage(last_seen: &[Option<Instant>; 6], seen: &[bool; 6], now: Instant) -> bool {
    last_seen
        .iter()
        .zip(seen)
        .any(|(last, &seen)| seen && last.is_some_and(|t| now.duration_since(t) > OUTAGE))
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

#[cfg(test)]
mod current_budget_tests {
    use super::*;

    fn drawing(amps: f32) -> [State; 6] {
        let mut state = [State::default(); 6];
        state[1].current = -amps; // a joint pulling the other way still counts
        state
    }

    #[test]
    fn a_servo_back_after_a_silence_is_an_outage_recovery() {
        let now = Instant::now();
        let long_ago = now - OUTAGE * 2;
        let mut last = [Some(now); 6];
        assert!(!back_after_outage(&last, &[true; 6], now));
        last[2] = Some(long_ago);
        assert!(back_after_outage(&last, &[true; 6], now));
        assert!(!back_after_outage(
            &last,
            &[true, true, false, true, true, true],
            now
        ));
        assert!(!back_after_outage(&[None; 6], &[true; 6], now)); // first contact is no outage
    }

    #[test]
    fn over_the_budget_the_goals_stay_gentle_for_a_while() {
        let mut until = 0;
        assert_eq!(
            goal_acceleration(10, &drawing(1.0), &mut until),
            feetech::feetech::GOAL_ACCELERATION
        );
        assert_eq!(
            goal_acceleration(11, &drawing(3.5), &mut until),
            GENTLE_ACCELERATION
        );
        assert_eq!(
            goal_acceleration(11 + GENTLE_TICKS - 1, &drawing(0.0), &mut until),
            GENTLE_ACCELERATION
        );
        assert_eq!(
            goal_acceleration(11 + GENTLE_TICKS, &drawing(0.0), &mut until),
            feetech::feetech::GOAL_ACCELERATION
        );
    }
}
