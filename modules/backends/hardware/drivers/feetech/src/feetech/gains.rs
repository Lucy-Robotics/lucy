use super::driver::{FeetechBusDriver, FeetechBusError};
use serial::SerialChannel;

const REG_P_COEFFICIENT: u8 = 0x15;
const REG_LOCK: u8 = 0x37;
const REG_MAXIMUM_ACCELERATION: u8 = 0x55;
/// The servo clamps every goal's acceleration to this; a new servo leaves the factory lower.
pub const MAXIMUM_ACCELERATION: u8 = 254;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PositionGains {
    pub p: u8,
    pub d: u8,
    pub i: u8,
}

impl PositionGains {
    pub const SO101: Self = Self { p: 16, d: 32, i: 0 };
}

impl<S: SerialChannel, const N: usize> FeetechBusDriver<S, N> {
    pub fn set_position_gains(
        &mut self,
        bus: &mut S,
        gains: PositionGains,
        delay: &mut impl FnMut(),
    ) -> Result<(), FeetechBusError> {
        self.sync_write_all(bus, REG_LOCK, &[[0u8]; N])?;
        delay();
        let written =
            self.sync_write_all(bus, REG_P_COEFFICIENT, &[[gains.p, gains.d, gains.i]; N]);
        delay();
        // As LeRobot's configure_motors: https://github.com/huggingface/lerobot/blob/09227cf4e/src/lerobot/motors/motors_bus.py#L589-L590
        let written = written.and(self.sync_write_all(
            bus,
            REG_MAXIMUM_ACCELERATION,
            &[[MAXIMUM_ACCELERATION]; N],
        ));
        delay();
        let locked = self.sync_write_all(bus, REG_LOCK, &[[1u8]; N]);
        written.and(locked)
    }
}
