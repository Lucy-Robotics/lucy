use communication::{Capabilities, SENSOR_INPUTS, Telemetry};
use embedded_hal::digital::{OutputPin, PinState};
use embedded_hal_0_2::adc::OneShot;
use rp2040_hal::adc::{Adc, AdcPin, TempSense};
use rp2040_hal::gpio::bank0::{Gpio22, Gpio24, Gpio25, Gpio29};
use rp2040_hal::gpio::{FunctionSioInput, FunctionSioOutput, Pin, PullDown, PullNone};
use servo2040_sense::{Readings, Scanner};

const _: () = assert!(
    SENSOR_INPUTS == servo2040_sense::SENSOR_INPUTS,
    "the protocol and the sense driver disagree on the number of sensor inputs"
);

type AddressPin<I> = Pin<I, FunctionSioOutput, PullDown>;
type SharedAdcPin = AdcPin<Pin<Gpio29, FunctionSioInput, PullNone>>;

pub struct SensorBank {
    adc: Adc,
    shared: SharedAdcPin,
    core_temperature: TempSense,
    address: (AddressPin<Gpio22>, AddressPin<Gpio24>, AddressPin<Gpio25>),
    scanner: Scanner,
}

impl SensorBank {
    pub fn new(
        adc: Adc,
        shared: SharedAdcPin,
        core_temperature: TempSense,
        address: (AddressPin<Gpio22>, AddressPin<Gpio24>, AddressPin<Gpio25>),
    ) -> Self {
        let mut bank = Self {
            adc,
            shared,
            core_temperature,
            address,
            scanner: Scanner::new(),
        };
        bank.select(bank.scanner.address());
        bank
    }

    fn select(&mut self, address: u8) {
        let [a0, a1, a2] = servo2040_sense::mux_levels(address).map(PinState::from);
        let _ = self.address.0.set_state(a0);
        let _ = self.address.1.set_state(a1);
        let _ = self.address.2.set_state(a2);
    }

    pub fn tick(&mut self) -> Option<Readings> {
        let raw: u16 = self.adc.read(&mut self.shared).unwrap_or(0);
        let adc = &mut self.adc;
        let core_temperature = &mut self.core_temperature;
        let report = self
            .scanner
            .record(raw, || adc.read(core_temperature).unwrap_or(0));
        self.select(self.scanner.address());
        report
    }
}

pub const fn capabilities(pwm_channels: u8, i2c_channels: u8) -> Capabilities {
    Capabilities {
        pwm_channels,
        i2c_channels,
        sensor_inputs: SENSOR_INPUTS as u8,
    }
}

pub fn telemetry(readings: &Readings) -> Telemetry {
    Telemetry {
        sensors: readings.sensors,
        voltage: readings.voltage,
        current: readings.current,
        temperature: readings.temperature,
    }
}
