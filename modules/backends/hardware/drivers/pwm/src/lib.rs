#![no_std]

pub trait PwmChannel {
    type Error;
    fn set_pwm(&mut self, pulse: u16) -> Result<(), Self::Error>;
}

pub trait PwmBus {
    type Error;
    fn set_pulse(&mut self, channel: u8, pulse: u16) -> Result<(), Self::Error>;
}
