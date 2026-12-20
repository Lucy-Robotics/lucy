use core::marker::PhantomData;
use firmware_core::actuator::ActuatorGroup;
use firmware_core::joint::{Command, State, TorqueStatus};
use firmware_core::utils::map_range;
use pwm::PwmBus;

use crate::pwm_servo::PwmServoConfig;

pub const PULSE_OFF: u16 = 0;

pub struct BankServo {
    pub slot: usize,
    pub channel: u8,
    pub config: PwmServoConfig,
}

pub trait BankEntry {
    fn slot(&self) -> usize;
    fn channel(&self) -> u8;
    fn servo_config(&self) -> PwmServoConfig;
}

impl BankEntry for BankServo {
    fn slot(&self) -> usize {
        self.slot
    }

    fn channel(&self) -> u8 {
        self.channel
    }

    fn servo_config(&self) -> PwmServoConfig {
        PwmServoConfig {
            amplitude: self.config.amplitude,
            min_pulse: self.config.min_pulse,
            max_pulse: self.config.max_pulse,
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum BankError {
    SlotOutOfRange { slot: usize },
    Bus,
}

pub struct PwmServoBank<B: PwmBus, E: BankEntry + 'static = BankServo> {
    _bus: PhantomData<fn() -> B>,
    servos: &'static [E],
}

impl<B: PwmBus, E: BankEntry + 'static> PwmServoBank<B, E> {
    pub fn new(servos: &'static [E]) -> Self {
        Self {
            _bus: PhantomData,
            servos,
        }
    }

    pub fn pulse_for(servo: &E, command: &Command) -> u16 {
        let position = command.position;
        if command.torque_enabled != TorqueStatus::Enabled || !position.is_finite() {
            return PULSE_OFF;
        }
        let config = servo.servo_config();
        let angle = position.clamp(0.0, config.amplitude);
        let pulse = map_range(
            angle,
            0.0,
            config.amplitude,
            config.min_pulse as f32,
            config.max_pulse as f32,
        ) + 0.5;
        (pulse as u16).clamp(config.min_pulse, config.max_pulse)
    }

    pub fn release_all(&mut self, bus: &mut B) -> Result<(), BankError> {
        let mut result = Ok(());
        for servo in self.servos {
            if bus.set_pulse(servo.channel(), PULSE_OFF).is_err() {
                result = Err(BankError::Bus);
            }
        }
        result
    }
}

impl<B: PwmBus, E: BankEntry + 'static> ActuatorGroup for PwmServoBank<B, E> {
    type Error = BankError;
    type Bus = B;

    fn update(
        &mut self,
        _tick: u64,
        bus: &mut Self::Bus,
        command: &mut [Command],
        _state: &mut [State],
    ) -> Result<(), Self::Error> {
        let mut result = Ok(());
        for servo in self.servos {
            let Some(cmd) = command.get(servo.slot()) else {
                self.release_all(bus)?;
                return Err(BankError::SlotOutOfRange { slot: servo.slot() });
            };
            let pulse = Self::pulse_for(servo, cmd);
            if bus.set_pulse(servo.channel(), pulse).is_err() {
                result = Err(BankError::Bus);
            }
        }
        result
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::f32::consts::PI;

    struct Pulses([Option<u16>; 4]);

    impl PwmBus for Pulses {
        type Error = ();
        fn set_pulse(&mut self, channel: u8, pulse: u16) -> Result<(), ()> {
            *self.0.get_mut(channel as usize).ok_or(())? = Some(pulse);
            Ok(())
        }
    }

    static SERVOS: [BankServo; 2] = [
        BankServo {
            slot: 0,
            channel: 1,
            config: PwmServoConfig {
                amplitude: PI,
                min_pulse: 500,
                max_pulse: 2500,
            },
        },
        BankServo {
            slot: 2,
            channel: 3,
            config: PwmServoConfig {
                amplitude: PI * 1.5,
                min_pulse: 600,
                max_pulse: 2400,
            },
        },
    ];

    fn command(position: f32, enabled: bool) -> Command {
        Command {
            position,
            torque_enabled: if enabled {
                TorqueStatus::Enabled
            } else {
                TorqueStatus::Disabled
            },
            ..Command::default()
        }
    }

    fn run(commands: [Command; 3]) -> (Pulses, Result<(), BankError>) {
        let mut bank = PwmServoBank::<Pulses>::new(&SERVOS);
        let mut bus = Pulses([None; 4]);
        let mut commands = commands;
        let result = bank.update(0, &mut bus, &mut commands, &mut [State::default(); 3]);
        (bus, result)
    }

    #[test]
    fn enabled_servos_get_their_own_pulse_on_their_own_channel() {
        let (bus, result) = run([
            command(PI / 2.0, true),
            command(0.0, false),
            command(PI * 0.75, true),
        ]);
        assert_eq!(result, Ok(()));
        assert_eq!(bus.0, [None, Some(1500), None, Some(1500)]);
    }

    #[test]
    fn disabled_servos_are_switched_off() {
        let (bus, _) = run([
            command(1.0, false),
            command(0.0, false),
            command(1.0, false),
        ]);
        assert_eq!(bus.0, [None, Some(0), None, Some(0)]);
    }

    #[test]
    fn positions_outside_the_travel_are_clamped_to_the_pulse_range() {
        let (bus, _) = run([
            command(-5.0, true),
            command(0.0, false),
            command(50.0, true),
        ]);
        assert_eq!(bus.0[1], Some(500));
        assert_eq!(bus.0[3], Some(2400));
    }

    #[test]
    fn a_non_finite_position_switches_the_servo_off() {
        let (bus, _) = run([
            command(f32::NAN, true),
            command(0.0, false),
            command(f32::INFINITY, true),
        ]);
        assert_eq!(bus.0, [None, Some(0), None, Some(0)]);
    }

    #[test]
    fn a_table_slot_beyond_the_commands_releases_every_output() {
        let mut bank = PwmServoBank::<Pulses>::new(&SERVOS);
        let mut bus = Pulses([Some(1500); 4]);
        let mut commands = [command(1.0, true)];
        let result = bank.update(0, &mut bus, &mut commands, &mut [State::default(); 1]);
        assert_eq!(result, Err(BankError::SlotOutOfRange { slot: 2 }));
        assert_eq!(bus.0[1], Some(0));
        assert_eq!(bus.0[3], Some(0));
    }

    #[test]
    fn a_bus_error_is_reported_but_the_other_servos_still_update() {
        static BAD: [BankServo; 2] = [
            BankServo {
                slot: 0,
                channel: 9,
                config: PwmServoConfig {
                    amplitude: PI,
                    min_pulse: 500,
                    max_pulse: 2500,
                },
            },
            BankServo {
                slot: 1,
                channel: 0,
                config: PwmServoConfig {
                    amplitude: PI,
                    min_pulse: 500,
                    max_pulse: 2500,
                },
            },
        ];
        let mut bank = PwmServoBank::<Pulses>::new(&BAD);
        let mut bus = Pulses([None; 4]);
        let mut commands = [command(PI, true), command(PI, true)];
        let result = bank.update(0, &mut bus, &mut commands, &mut [State::default(); 2]);
        assert_eq!(result, Err(BankError::Bus));
        assert_eq!(bus.0[0], Some(2500));
    }

    struct Row {
        slot: usize,
        channel: u8,
        amplitude: f32,
    }

    impl BankEntry for Row {
        fn slot(&self) -> usize {
            self.slot
        }

        fn channel(&self) -> u8 {
            self.channel
        }

        fn servo_config(&self) -> PwmServoConfig {
            PwmServoConfig {
                amplitude: self.amplitude,
                min_pulse: 1000,
                max_pulse: 2000,
            }
        }
    }

    #[test]
    fn a_table_of_any_entry_type_drives_the_bank() {
        static ROWS: [Row; 1] = [Row {
            slot: 1,
            channel: 2,
            amplitude: PI,
        }];
        let mut bank = PwmServoBank::<Pulses, Row>::new(&ROWS);
        let mut bus = Pulses([None; 4]);
        let mut commands = [command(0.0, false), command(PI / 2.0, true)];
        let result = bank.update(0, &mut bus, &mut commands, &mut [State::default(); 2]);
        assert_eq!(result, Ok(()));
        assert_eq!(bus.0, [None, None, Some(1500), None]);
    }

    #[test]
    fn release_all_switches_every_output_off() {
        let mut bank = PwmServoBank::<Pulses>::new(&SERVOS);
        let mut bus = Pulses([Some(1500); 4]);
        assert_eq!(bank.release_all(&mut bus), Ok(()));
        assert_eq!((bus.0[1], bus.0[3]), (Some(0), Some(0)));
    }
}
