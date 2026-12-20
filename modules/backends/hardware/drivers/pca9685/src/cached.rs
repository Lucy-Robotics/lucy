use embedded_hal::i2c::I2c;
use pwm::PwmBus;

use crate::{CHANNELS, Error, Pca9685};

#[derive(Debug, PartialEq, Eq)]
pub enum CachedError<E> {
    NotReady,
    Chip(Error<E>),
}

pub struct CachedPca<I2C> {
    chip: Pca9685<I2C>,
    frequency_hz: u32,
    ready: bool,
    last: [u16; CHANNELS as usize],
}

impl<I2C: I2c> CachedPca<I2C> {
    pub fn new(chip: Pca9685<I2C>, frequency_hz: u32) -> Self {
        Self {
            chip,
            frequency_hz,
            ready: false,
            last: [0; CHANNELS as usize],
        }
    }

    pub fn is_ready(&self) -> bool {
        self.ready
    }

    pub fn connect(&mut self) -> Result<(), Error<I2C::Error>> {
        self.ready = false;
        self.chip.init(self.frequency_hz)?;
        self.last = [0; CHANNELS as usize];
        self.ready = true;
        Ok(())
    }

    pub fn probe(&mut self) -> bool {
        self.chip.probe()
    }
}

impl<I2C: I2c> PwmBus for CachedPca<I2C> {
    type Error = CachedError<I2C::Error>;

    fn set_pulse(&mut self, channel: u8, pulse: u16) -> Result<(), Self::Error> {
        if channel >= CHANNELS {
            return Err(CachedError::Chip(Error::Channel(channel)));
        }
        if !self.ready {
            return if pulse == 0 {
                Ok(())
            } else {
                Err(CachedError::NotReady)
            };
        }
        if self.last[channel as usize] == pulse {
            return Ok(());
        }
        match self.chip.set_pulse_us(channel, pulse) {
            Ok(()) => {
                self.last[channel as usize] = pulse;
                Ok(())
            }
            Err(error) => {
                if matches!(error, Error::Bus(_)) {
                    self.ready = false;
                }
                Err(CachedError::Chip(error))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use embedded_hal::i2c::{ErrorKind, ErrorType, Operation};

    #[derive(Default)]
    struct Mock {
        writes: usize,
        fail: bool,
    }

    impl ErrorType for Mock {
        type Error = ErrorKind;
    }

    impl I2c for Mock {
        fn transaction(
            &mut self,
            _address: u8,
            operations: &mut [Operation<'_>],
        ) -> Result<(), Self::Error> {
            if self.fail {
                return Err(ErrorKind::Other);
            }
            self.writes += operations
                .iter()
                .filter(|op| matches!(op, Operation::Write(_)))
                .count();
            Ok(())
        }
    }

    fn connected() -> CachedPca<Mock> {
        let mut pca = CachedPca::new(Pca9685::new(Mock::default(), 0x40), 50);
        pca.connect().unwrap();
        pca
    }

    fn writes(pca: &CachedPca<Mock>) -> usize {
        pca.chip.i2c.writes
    }

    #[test]
    fn nothing_is_driven_before_the_chip_has_been_connected() {
        let mut pca = CachedPca::new(Pca9685::new(Mock::default(), 0x40), 50);
        assert_eq!(pca.set_pulse(0, 1500), Err(CachedError::NotReady));
        assert_eq!(pca.set_pulse(0, 0), Ok(()));
        assert_eq!(writes(&pca), 0);
    }

    #[test]
    fn an_unchanged_pulse_costs_no_bus_traffic() {
        let mut pca = connected();
        pca.set_pulse(3, 1500).unwrap();
        let after_first = writes(&pca);
        pca.set_pulse(3, 1500).unwrap();
        assert_eq!(writes(&pca), after_first);
        pca.set_pulse(3, 1600).unwrap();
        assert_eq!(writes(&pca), after_first + 1);
    }

    #[test]
    fn a_channel_that_is_already_off_is_not_written_off_again() {
        let mut pca = connected();
        let before = writes(&pca);
        pca.set_pulse(5, 0).unwrap();
        assert_eq!(writes(&pca), before);
    }

    #[test]
    fn a_bus_failure_stops_driving_until_the_chip_is_connected_again() {
        let mut pca = connected();
        pca.set_pulse(0, 1500).unwrap();
        pca.chip.i2c.fail = true;
        assert!(matches!(
            pca.set_pulse(0, 1600),
            Err(CachedError::Chip(Error::Bus(_)))
        ));
        assert!(!pca.is_ready());
        pca.chip.i2c.fail = false;
        assert_eq!(pca.set_pulse(0, 1600), Err(CachedError::NotReady));
        pca.connect().unwrap();
        assert!(pca.is_ready());
        pca.set_pulse(0, 1600).unwrap();
    }

    #[test]
    fn a_failed_connect_leaves_the_chip_not_ready() {
        let mut pca = CachedPca::new(Pca9685::new(Mock::default(), 0x40), 50);
        pca.chip.i2c.fail = true;
        assert!(pca.connect().is_err());
        assert!(!pca.is_ready());
    }

    #[test]
    fn connecting_again_forgets_the_cache_so_every_pulse_is_rewritten() {
        let mut pca = connected();
        pca.set_pulse(2, 1500).unwrap();
        pca.connect().unwrap();
        let before = writes(&pca);
        pca.set_pulse(2, 1500).unwrap();
        assert_eq!(writes(&pca), before + 1);
    }

    #[test]
    fn a_channel_beyond_sixteen_is_refused() {
        let mut pca = connected();
        assert_eq!(
            pca.set_pulse(16, 1500),
            Err(CachedError::Chip(Error::Channel(16)))
        );
    }
}
