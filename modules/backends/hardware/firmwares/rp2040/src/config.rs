use firmware_core::actuator::ActuatorGroup;
use firmware_core::joint::*;
use firmware_core::robot::Robot;

use feetech::feetech::{FeetechBusConfig, FeetechBusDriver};
use security::limits::PositionLimitGuard;
use security::thermal::{ThermalGuard, ThermalLimit};

use crate::board::Resources;
use crate::board::Uart0Channel;

use core::f32::consts::{PI, TAU};

pub const JOINTS: usize = 6;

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

pub const FEETECH_0: FeetechBusConfig<6> = FeetechBusConfig::SO101;

pub const THERMAL_LIMITS: [ThermalLimit; JOINTS] = [ThermalLimit::new(65.0, 55.0); JOINTS];

pub fn get_robot() -> LucyRobot {
    Robot::new(
        &JOINTS_CONFIG,
        (
            ThermalGuard::new(&THERMAL_LIMITS),
            PositionLimitGuard::new(&JOINTS_CONFIG),
        ),
    )
}

pub fn robot_tick(tick: u64, robot: &mut LucyRobot, resources: &mut Resources) -> bool {
    let mut driver = FeetechBusDriver::<Uart0Channel, 6>::new(&FEETECH_0);
    robot.tick(|command, state| {
        driver
            .update(
                tick,
                &mut resources.uart0,
                &mut command[0..6],
                &mut state[0..6],
            )
            .is_ok()
    })
}
