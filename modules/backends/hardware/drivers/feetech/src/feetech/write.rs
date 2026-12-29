use super::driver::{FeetechBusDriver, FeetechBusError, FeetechServoConfig};
use super::homing::MAX_TICK;
use super::protocol::{RequestBuilder, SYNC_WRITE};
use serial::SerialChannel;

use firmware_core::joint::*;
use firmware_core::utils::map_range;

pub const GOAL_ACCELERATION: u8 = 254;

fn goal_speed(velocity: f32, cfg: &FeetechServoConfig) -> u16 {
    if velocity.is_nan() || velocity <= 0.0 {
        return 0;
    }
    let steps = velocity * cfg.max_pulse.abs_diff(cfg.min_pulse) as f32 / cfg.amplitude;
    (steps + 0.5).clamp(1.0, i16::MAX as f32) as u16
}

impl<S: SerialChannel, const N: usize> FeetechBusDriver<S, N> {
    pub fn set_position(
        &mut self,
        bus: &mut S,
        command: &[Command],
    ) -> Result<(), FeetechBusError> {
        const SYNC_WRITE_CHUNK_LEN: usize = 8;
        const SYNC_WRITE_DATA_LEN: u8 = 7;

        let mut payload = [0u8; 128];

        let max_payload_len = N * SYNC_WRITE_CHUNK_LEN;
        if max_payload_len > payload.len() {
            return Err(FeetechBusError::OutOfLimits);
        }

        let mut count = 0usize;
        for (&cfg, &cmd) in self.config.servos.iter().zip(command.iter()) {
            if cmd.torque_enabled != TorqueStatus::Enabled {
                continue;
            }

            let time: u16 = 0;
            let velocity = goal_speed(cmd.velocity, &cfg);
            let goal = map_range(
                cmd.position,
                0 as f32,
                cfg.amplitude,
                cfg.min_pulse as f32,
                cfg.max_pulse as f32,
            );
            let pulse = ((goal + 0.5) as u16).min(MAX_TICK);

            let [pos_l, pos_h] = pulse.to_le_bytes();
            let [time_l, time_h] = time.to_le_bytes();
            let [spd_l, spd_h] = velocity.to_le_bytes();

            let offset = count * SYNC_WRITE_CHUNK_LEN;
            payload[offset..offset + SYNC_WRITE_CHUNK_LEN].copy_from_slice(&[
                cfg.id,
                GOAL_ACCELERATION,
                pos_l,
                pos_h,
                time_l,
                time_h,
                spd_l,
                spd_h,
            ]);
            count += 1;
        }

        if count == 0 {
            return Ok(());
        }

        let payload = &payload[..count * SYNC_WRITE_CHUNK_LEN];

        const REG_ACCELERATION: u8 = 0x29;

        let (frame, size) = RequestBuilder::<144>::new()
            .set_id(0xFE)
            .set_instruction(SYNC_WRITE)
            .set_register(REG_ACCELERATION)
            .set_sync_length(SYNC_WRITE_DATA_LEN)
            .build(payload)
            .map_err(|_| FeetechBusError::OutOfLimits)?;

        bus.clear()
            .map_err(|_| FeetechBusError::CommunicationError)?;

        bus.write(&frame[..size])
            .map_err(|_| FeetechBusError::CommunicationError)?;

        Ok(())
    }

    pub fn set_torque(&mut self, bus: &mut S, command: &[Command]) -> Result<(), FeetechBusError> {
        const REG_TORQUE_ENABLE: u8 = 0x28;

        let mut values = [[0u8; 1]; N];
        for (cmd, value) in command.iter().zip(values.iter_mut()) {
            value[0] = match cmd.torque_enabled {
                TorqueStatus::Enabled => 1,
                TorqueStatus::Disabled => 0,
            };
        }

        self.sync_write_all(bus, REG_TORQUE_ENABLE, &values)
    }

    /// Shared by the control loop (`set_torque`) and EEPROM homing (`write_homing`).
    pub(super) fn sync_write_all<const D: usize>(
        &self,
        bus: &mut S,
        register: u8,
        values: &[[u8; D]; N],
    ) -> Result<(), FeetechBusError> {
        let chunk = D + 1;
        let mut payload = [0u8; 64];
        if N * chunk > payload.len() {
            return Err(FeetechBusError::OutOfLimits);
        }
        for (i, (cfg, value)) in self.config.servos.iter().zip(values.iter()).enumerate() {
            payload[i * chunk] = cfg.id;
            payload[i * chunk + 1..(i + 1) * chunk].copy_from_slice(value);
        }

        self.send_sync_write(bus, register, D, &payload[..N * chunk])
    }

    pub(super) fn sync_write_one<const D: usize>(
        &self,
        bus: &mut S,
        id: u8,
        register: u8,
        value: [u8; D],
    ) -> Result<(), FeetechBusError> {
        let mut payload = [0u8; 16];
        if D + 1 > payload.len() {
            return Err(FeetechBusError::OutOfLimits);
        }
        payload[0] = id;
        payload[1..=D].copy_from_slice(&value);
        self.send_sync_write(bus, register, D, &payload[..D + 1])
    }

    fn send_sync_write(
        &self,
        bus: &mut S,
        register: u8,
        data_len: usize,
        payload: &[u8],
    ) -> Result<(), FeetechBusError> {
        let (frame, size) = RequestBuilder::<80>::new()
            .set_id(0xFE)
            .set_instruction(SYNC_WRITE)
            .set_register(register)
            .set_sync_length(data_len as u8)
            .build(payload)
            .map_err(|_| FeetechBusError::OutOfLimits)?;

        bus.clear()
            .map_err(|_| FeetechBusError::CommunicationError)?;
        bus.write(&frame[..size])
            .map_err(|_| FeetechBusError::CommunicationError)
    }
}
