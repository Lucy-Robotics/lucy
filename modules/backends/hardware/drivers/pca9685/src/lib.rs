#![no_std]

use embedded_hal::i2c::I2c;
use pwm::PwmBus;

pub mod cached;

pub const CHANNELS: u8 = 16;
pub const OSCILLATOR_HZ: u32 = 25_000_000;
pub const COUNTS: u32 = 4096;
pub const PRESCALE_MIN: u8 = 3;
pub const PRESCALE_MAX: u8 = 255;
pub const DEFAULT_ADDRESS: u8 = 0x40;

const MODE1: u8 = 0x00;
const MODE2: u8 = 0x01;
const LED0_ON_L: u8 = 0x06;
const ALL_LED_OFF_H: u8 = 0xFD;
const PRESCALE: u8 = 0xFE;

const MODE1_SLEEP: u8 = 0x10;
const MODE1_AUTO_INCREMENT: u8 = 0x20;
const MODE1_RESTART: u8 = 0x80;
const MODE2_TOTEM_POLE: u8 = 0x04;
const FULL_OFF: u8 = 0x10;

#[derive(Debug, PartialEq, Eq)]
pub enum Error<E> {
    Bus(E),
    Channel(u8),
    Frequency(u32),
    Pulse(u16),
}

pub struct Pca9685<I2C> {
    i2c: I2C,
    address: u8,
    frequency_hz: u32,
}

pub const fn prescale_for(frequency_hz: u32) -> Option<u8> {
    if frequency_hz == 0 {
        return None;
    }
    let divisor = COUNTS * frequency_hz;
    let value = (OSCILLATOR_HZ + divisor / 2) / divisor;
    if value < PRESCALE_MIN as u32 + 1 || value > PRESCALE_MAX as u32 + 1 {
        return None;
    }
    Some((value - 1) as u8)
}

pub const fn counts_for(pulse_us: u16, frequency_hz: u32) -> u16 {
    let counts = (pulse_us as u32 * frequency_hz * COUNTS + 500_000) / 1_000_000;
    if counts > COUNTS - 1 {
        (COUNTS - 1) as u16
    } else {
        counts as u16
    }
}

impl<I2C: I2c> Pca9685<I2C> {
    pub fn new(i2c: I2C, address: u8) -> Self {
        Self {
            i2c,
            address,
            frequency_hz: 0,
        }
    }

    pub fn init(&mut self, frequency_hz: u32) -> Result<(), Error<I2C::Error>> {
        let prescale = prescale_for(frequency_hz).ok_or(Error::Frequency(frequency_hz))?;
        self.write(MODE1, &[MODE1_SLEEP])?;
        self.all_off()?;
        self.write(PRESCALE, &[prescale])?;
        self.write(MODE2, &[MODE2_TOTEM_POLE])?;
        self.write(MODE1, &[MODE1_AUTO_INCREMENT])?;
        self.write(MODE1, &[MODE1_AUTO_INCREMENT | MODE1_RESTART])?;
        self.frequency_hz = frequency_hz;
        Ok(())
    }

    pub fn probe(&mut self) -> bool {
        let mut mode = [0u8];
        self.i2c
            .write_read(self.address, &[MODE1], &mut mode)
            .is_ok()
    }

    pub fn all_off(&mut self) -> Result<(), Error<I2C::Error>> {
        self.write(ALL_LED_OFF_H, &[FULL_OFF])
    }

    pub fn set_off(&mut self, channel: u8) -> Result<(), Error<I2C::Error>> {
        self.check(channel)?;
        self.write(LED0_ON_L + 4 * channel, &[0, 0, 0, FULL_OFF])
    }

    pub fn set_pulse_us(&mut self, channel: u8, pulse_us: u16) -> Result<(), Error<I2C::Error>> {
        self.check(channel)?;
        if pulse_us == 0 {
            return self.set_off(channel);
        }
        if self.frequency_hz == 0 {
            return Err(Error::Frequency(0));
        }
        let off = counts_for(pulse_us, self.frequency_hz);
        if off == 0 {
            return Err(Error::Pulse(pulse_us));
        }
        self.write(
            LED0_ON_L + 4 * channel,
            &[0, 0, (off & 0xFF) as u8, (off >> 8) as u8],
        )
    }

    pub fn release(self) -> I2C {
        self.i2c
    }

    fn check(&self, channel: u8) -> Result<(), Error<I2C::Error>> {
        if channel >= CHANNELS {
            return Err(Error::Channel(channel));
        }
        Ok(())
    }

    fn write(&mut self, register: u8, data: &[u8]) -> Result<(), Error<I2C::Error>> {
        let mut frame = [0u8; 5];
        frame[0] = register;
        frame[1..=data.len()].copy_from_slice(data);
        self.i2c
            .write(self.address, &frame[..=data.len()])
            .map_err(Error::Bus)
    }
}

impl<I2C: I2c> PwmBus for Pca9685<I2C> {
    type Error = Error<I2C::Error>;

    fn set_pulse(&mut self, channel: u8, pulse: u16) -> Result<(), Self::Error> {
        self.set_pulse_us(channel, pulse)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use embedded_hal::i2c::{ErrorKind, ErrorType, Operation};

    #[derive(Default)]
    struct Mock {
        writes: [[u8; 6]; 16],
        lengths: [usize; 16],
        count: usize,
        fail: bool,
    }

    impl ErrorType for Mock {
        type Error = ErrorKind;
    }

    impl I2c for Mock {
        fn transaction(
            &mut self,
            address: u8,
            operations: &mut [Operation<'_>],
        ) -> Result<(), Self::Error> {
            if self.fail || address != 0x41 {
                return Err(ErrorKind::Other);
            }
            for operation in operations.iter_mut() {
                if let Operation::Write(bytes) = operation {
                    self.writes[self.count][..bytes.len()].copy_from_slice(bytes);
                    self.lengths[self.count] = bytes.len();
                    self.count += 1;
                }
            }
            Ok(())
        }
    }

    fn driver() -> Pca9685<Mock> {
        Pca9685::new(Mock::default(), 0x41)
    }

    fn sent(driver: &Pca9685<Mock>, index: usize) -> &[u8] {
        &driver.i2c.writes[index][..driver.i2c.lengths[index]]
    }

    #[test]
    fn fifty_hertz_prescale_is_121() {
        assert_eq!(prescale_for(50), Some(121));
        assert_eq!(prescale_for(60), Some(101));
    }

    #[test]
    fn unreachable_frequencies_have_no_prescale() {
        assert_eq!(prescale_for(0), None);
        assert_eq!(prescale_for(5), None);
        assert_eq!(prescale_for(5000), None);
    }

    #[test]
    fn a_pulse_becomes_counts_of_the_period() {
        assert_eq!(counts_for(1500, 50), 307);
        assert_eq!(counts_for(2500, 50), 512);
        assert_eq!(counts_for(20_000, 50), 4095);
    }

    #[test]
    fn init_switches_everything_off_before_it_sets_the_frequency() {
        let mut d = driver();
        d.init(50).unwrap();
        assert_eq!(sent(&d, 0), &[MODE1, MODE1_SLEEP]);
        assert_eq!(sent(&d, 1), &[ALL_LED_OFF_H, FULL_OFF]);
        assert_eq!(sent(&d, 2), &[PRESCALE, 121]);
        assert_eq!(d.i2c.count, 6);
    }

    #[test]
    fn init_rejects_a_frequency_the_chip_cannot_make_and_writes_nothing() {
        let mut d = driver();
        assert_eq!(d.init(5), Err(Error::Frequency(5)));
        assert_eq!(d.i2c.count, 0);
    }

    #[test]
    fn a_pulse_is_written_to_the_channel_registers() {
        let mut d = driver();
        d.init(50).unwrap();
        let before = d.i2c.count;
        d.set_pulse_us(3, 1500).unwrap();
        assert_eq!(sent(&d, before), &[LED0_ON_L + 12, 0, 0, 0x33, 0x01]);
    }

    #[test]
    fn pulse_zero_switches_the_channel_off() {
        let mut d = driver();
        d.init(50).unwrap();
        let before = d.i2c.count;
        d.set_pulse(5, 0).unwrap();
        assert_eq!(sent(&d, before), &[LED0_ON_L + 20, 0, 0, 0, FULL_OFF]);
    }

    #[test]
    fn a_channel_beyond_sixteen_is_refused_without_a_bus_write() {
        let mut d = driver();
        d.init(50).unwrap();
        let before = d.i2c.count;
        assert_eq!(d.set_pulse_us(16, 1500), Err(Error::Channel(16)));
        assert_eq!(d.i2c.count, before);
    }

    #[test]
    fn a_pulse_before_init_is_refused() {
        let mut d = driver();
        assert_eq!(d.set_pulse_us(0, 1500), Err(Error::Frequency(0)));
        assert_eq!(d.i2c.count, 0);
    }

    #[test]
    fn a_bus_failure_is_reported() {
        let mut d = driver();
        d.i2c.fail = true;
        assert_eq!(d.all_off(), Err(Error::Bus(ErrorKind::Other)));
    }

    #[test]
    fn probe_follows_the_address() {
        let mut d = Pca9685::new(Mock::default(), 0x40);
        assert!(!d.probe());
    }
}
