use super::driver::{FeetechBusDriver, FeetechBusError};
use serial::SerialChannel;

const REG_MAX_TORQUE_LIMIT: u8 = 0x10;
const REG_PROTECTION_CURRENT: u8 = 0x1C;
const REG_OVERLOAD_TORQUE: u8 = 0x24;
const REG_TORQUE_LIMIT: u8 = 0x30;
const REG_LOCK: u8 = 0x37;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ServoProtection {
    pub max_torque: u16,
    pub protection_current: u16,
    pub overload_torque: u8,
}

impl ServoProtection {
    pub const SO101_GRIPPER: Self = Self {
        max_torque: 500,
        protection_current: 250,
        overload_torque: 25,
    };
}

impl<S: SerialChannel, const N: usize> FeetechBusDriver<S, N> {
    pub fn set_servo_protection(
        &mut self,
        bus: &mut S,
        id: u8,
        protection: ServoProtection,
        delay: &mut impl FnMut(),
    ) -> Result<(), FeetechBusError> {
        self.sync_write_one(bus, id, REG_LOCK, [0])?;
        delay();
        let written = self.write_protection(bus, id, protection, delay);
        delay();
        let locked = self.sync_write_one(bus, id, REG_LOCK, [1]);
        written.and(locked)
    }

    fn write_protection(
        &mut self,
        bus: &mut S,
        id: u8,
        protection: ServoProtection,
        delay: &mut impl FnMut(),
    ) -> Result<(), FeetechBusError> {
        let max_torque = protection.max_torque.to_le_bytes();
        self.sync_write_one(bus, id, REG_MAX_TORQUE_LIMIT, max_torque)?;
        delay();
        self.sync_write_one(
            bus,
            id,
            REG_PROTECTION_CURRENT,
            protection.protection_current.to_le_bytes(),
        )?;
        delay();
        self.sync_write_one(bus, id, REG_OVERLOAD_TORQUE, [protection.overload_torque])?;
        delay();
        self.sync_write_one(bus, id, REG_TORQUE_LIMIT, max_torque)
    }
}
