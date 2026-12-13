use feetech::feetech::{FeetechBusConfig, FeetechBusDriver, FeetechServoConfig, GOAL_ACCELERATION};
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

static CONFIG: FeetechBusConfig<2> = FeetechBusConfig {
    servos: [
        FeetechServoConfig { id: 1, ..DEFAULT },
        FeetechServoConfig { id: 2, ..DEFAULT },
    ],
};

const DEFAULT: FeetechServoConfig = FeetechServoConfig {
    id: 0,
    amplitude: core::f32::consts::TAU,
    min_pulse: 0,
    max_pulse: 4096,
    torque: 2.94,
    gear_ratio: 1.0,
    stall_current: 2.7,
    no_load_current: 0.18,
    current_lsb: 0.0065,
};

#[test]
fn every_goal_resends_the_acceleration_a_restarted_servo_forgets() {
    let mut bus = CaptureBus::default();
    let command = Command {
        torque_enabled: TorqueStatus::Enabled,
        ..Command::default()
    };

    FeetechBusDriver::new(&CONFIG)
        .set_position(&mut bus, &[command; 2])
        .unwrap();

    let frame = &bus.frames[0];
    assert_eq!(frame[5], 0x29);
    assert_eq!(frame[6], 7);
    assert_eq!(frame[7..9], [1, GOAL_ACCELERATION]);
    assert_eq!(frame[15..17], [2, GOAL_ACCELERATION]);
}
