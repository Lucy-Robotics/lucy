use core::f32::consts::TAU;

use feetech::feetech::{FeetechBusConfig, FeetechBusDriver, FeetechServoConfig};
use firmware_core::joint::{Command, TorqueStatus};
use serial::SerialChannel;

#[derive(Default)]
struct CaptureBus {
    frames: Vec<Vec<u8>>,
}

impl SerialChannel for CaptureBus {
    type Error = ();

    fn write(&mut self, bytes: &[u8]) -> Result<(), ()> {
        self.frames.push(bytes.to_vec());
        Ok(())
    }

    fn read(&mut self, _buffer: &mut [u8]) -> Result<usize, ()> {
        Ok(0)
    }

    fn clear(&mut self) -> Result<(), ()> {
        Ok(())
    }
}

static CONFIG: FeetechBusConfig<1> = FeetechBusConfig {
    servos: [FeetechServoConfig {
        id: 1,
        amplitude: TAU,
        min_pulse: 0,
        max_pulse: 4095,
        ..FALLBACK
    }],
};

const FALLBACK: FeetechServoConfig = FeetechServoConfig {
    id: 0,
    amplitude: TAU,
    min_pulse: 0,
    max_pulse: 4095,
    torque: 0.0,
    gear_ratio: 1.0,
    stall_current: 0.0,
    no_load_current: 0.0,
    current_lsb: 0.0,
};

fn sent_goal_speed(velocity: f32) -> u16 {
    let mut bus = CaptureBus::default();
    let command = Command {
        velocity,
        torque_enabled: TorqueStatus::Enabled,
        ..Command::default()
    };
    FeetechBusDriver::new(&CONFIG)
        .set_position(&mut bus, &[command])
        .unwrap();
    let frame = &bus.frames[0];
    u16::from_le_bytes([frame[12], frame[13]])
}

#[test]
fn goal_speed_is_the_limit_in_steps_per_second() {
    assert_eq!(sent_goal_speed(0.0), 0);
    assert_eq!(sent_goal_speed(f32::NAN), 0);
    assert_eq!(sent_goal_speed(-1.0), 0);
    assert_eq!(sent_goal_speed(TAU), 4095);
    assert_eq!(sent_goal_speed(1e-6), 1);
    assert_eq!(sent_goal_speed(1e6), i16::MAX as u16);
}
