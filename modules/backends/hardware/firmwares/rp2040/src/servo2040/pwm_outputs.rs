use embedded_hal::pwm::SetDutyCycle;
use pwm::PwmBus;
use rp2040_hal::pwm::{FreeRunning, Pwm0, Pwm1, Pwm2, Pwm3, Pwm4, Pwm5, Pwm6, Pwm7, Slice};

pub const DRIVEN_CHANNELS: usize = 16;
pub const PERIOD_TICKS: u16 = 20_000;
pub const CLOCK_DIVIDER: u8 = 125;

#[derive(Debug, PartialEq, Eq)]
pub enum OutputError {
    Unsupported(u8),
    TooLong(u16),
}

pub struct PwmOutputs {
    pub s0: Slice<Pwm0, FreeRunning>,
    pub s1: Slice<Pwm1, FreeRunning>,
    pub s2: Slice<Pwm2, FreeRunning>,
    pub s3: Slice<Pwm3, FreeRunning>,
    pub s4: Slice<Pwm4, FreeRunning>,
    pub s5: Slice<Pwm5, FreeRunning>,
    pub s6: Slice<Pwm6, FreeRunning>,
    pub s7: Slice<Pwm7, FreeRunning>,
}

macro_rules! write_duty {
    ($slice:expr, $side:ident, $pulse:expr) => {
        $slice
            .$side
            .set_duty_cycle($pulse)
            .map_err(|_| OutputError::TooLong($pulse))
    };
}

impl PwmBus for PwmOutputs {
    type Error = OutputError;

    fn set_pulse(&mut self, channel: u8, pulse: u16) -> Result<(), Self::Error> {
        if pulse >= PERIOD_TICKS {
            return Err(OutputError::TooLong(pulse));
        }
        match channel {
            0 => write_duty!(self.s0, channel_a, pulse),
            1 => write_duty!(self.s0, channel_b, pulse),
            2 => write_duty!(self.s1, channel_a, pulse),
            3 => write_duty!(self.s1, channel_b, pulse),
            4 => write_duty!(self.s2, channel_a, pulse),
            5 => write_duty!(self.s2, channel_b, pulse),
            6 => write_duty!(self.s3, channel_a, pulse),
            7 => write_duty!(self.s3, channel_b, pulse),
            8 => write_duty!(self.s4, channel_a, pulse),
            9 => write_duty!(self.s4, channel_b, pulse),
            10 => write_duty!(self.s5, channel_a, pulse),
            11 => write_duty!(self.s5, channel_b, pulse),
            12 => write_duty!(self.s6, channel_a, pulse),
            13 => write_duty!(self.s6, channel_b, pulse),
            14 => write_duty!(self.s7, channel_a, pulse),
            15 => write_duty!(self.s7, channel_b, pulse),
            _ if pulse == 0 => Ok(()),
            _ => Err(OutputError::Unsupported(channel)),
        }
    }
}
