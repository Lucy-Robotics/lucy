use core::f32::consts::TAU;

use super::driver::{FeetechBusConfig, FeetechServoConfig};

const fn servo(id: u8) -> FeetechServoConfig {
    FeetechServoConfig {
        id,
        amplitude: TAU,
        min_pulse: 0,
        max_pulse: 4096,
        torque: 2.94,
        gear_ratio: 1.0,
        stall_current: 2.7,
        no_load_current: 0.18,
        current_lsb: 0.0065,
    }
}

impl FeetechBusConfig<6> {
    pub const SO101: Self = Self {
        servos: [servo(1), servo(2), servo(3), servo(4), servo(5), servo(6)],
    };
}
