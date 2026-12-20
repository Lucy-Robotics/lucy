#![no_std]

pub const SENSOR_INPUTS: usize = 6;
pub const ADC_MAX: u16 = 4095;
pub const ADC_REFERENCE_V: f32 = 3.3;

pub const SHARED_ADC_PIN: u8 = 29;
pub const ADDR_PINS: [u8; 3] = [22, 24, 25];
pub const SENSOR_ADDRS: [u8; SENSOR_INPUTS] = [0b000, 0b001, 0b010, 0b011, 0b100, 0b101];
pub const VOLTAGE_SENSE_ADDR: u8 = 0b110;
pub const CURRENT_SENSE_ADDR: u8 = 0b111;

pub const SHUNT_RESISTOR_OHM: f32 = 0.003;
pub const CURRENT_GAIN: f32 = 69.0;
pub const CURRENT_OFFSET_V: f32 = -0.02;
pub const VOLTAGE_GAIN: f32 = 3.9 / 13.9;

const TEMP_SENSOR_AT_27C_V: f32 = 0.706;
const TEMP_SENSOR_SLOPE_V_PER_C: f32 = 0.001721;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Readings {
    pub sensors: [f32; SENSOR_INPUTS],
    pub voltage: f32,
    pub current: f32,
    pub temperature: f32,
}

pub const fn mux_levels(addr: u8) -> [bool; 3] {
    [addr & 0b001 != 0, addr & 0b010 != 0, addr & 0b100 != 0]
}

pub fn adc_volts(raw: u16) -> f32 {
    raw.min(ADC_MAX) as f32 / ADC_MAX as f32 * ADC_REFERENCE_V
}

pub fn sensor_volts(raw: u16) -> f32 {
    adc_volts(raw)
}

pub fn bus_voltage(raw: u16) -> f32 {
    adc_volts(raw) / VOLTAGE_GAIN
}

pub fn current_amps(raw: u16) -> f32 {
    ((adc_volts(raw) + CURRENT_OFFSET_V) / CURRENT_GAIN / SHUNT_RESISTOR_OHM).max(0.0)
}

pub fn core_temperature_c(raw: u16) -> f32 {
    27.0 - (adc_volts(raw) - TEMP_SENSOR_AT_27C_V) / TEMP_SENSOR_SLOPE_V_PER_C
}

pub fn readings(
    sensors: [u16; SENSOR_INPUTS],
    voltage: u16,
    current: u16,
    core_temperature: Option<u16>,
) -> Readings {
    Readings {
        sensors: sensors.map(sensor_volts),
        voltage: bus_voltage(voltage),
        current: current_amps(current),
        temperature: core_temperature.map_or(f32::NAN, core_temperature_c),
    }
}

const SCAN_STEPS: usize = SENSOR_INPUTS + 2;

#[derive(Debug, Clone, Copy)]
pub struct Scanner {
    step: usize,
    raw: [u16; SCAN_STEPS],
}

impl Scanner {
    pub const fn new() -> Self {
        Self {
            step: 0,
            raw: [0; SCAN_STEPS],
        }
    }

    pub const fn address(&self) -> u8 {
        self.step as u8
    }

    pub fn record(&mut self, raw: u16, core_temperature: impl FnOnce() -> u16) -> Option<Readings> {
        self.raw[self.step] = raw;
        self.step += 1;
        if self.step < SCAN_STEPS {
            return None;
        }
        self.step = 0;
        let mut sensors = [0; SENSOR_INPUTS];
        sensors.copy_from_slice(&self.raw[..SENSOR_INPUTS]);
        Some(readings(
            sensors,
            self.raw[VOLTAGE_SENSE_ADDR as usize],
            self.raw[CURRENT_SENSE_ADDR as usize],
            Some(core_temperature()),
        ))
    }
}

impl Default for Scanner {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(a: f32, b: f32) -> bool {
        (a - b).abs() < 0.01
    }

    #[test]
    fn every_input_and_both_sense_lines_have_a_distinct_mux_address() {
        let mut all = [0u8; 8];
        all[..6].copy_from_slice(&SENSOR_ADDRS);
        all[6] = VOLTAGE_SENSE_ADDR;
        all[7] = CURRENT_SENSE_ADDR;
        for (i, a) in all.iter().enumerate() {
            assert_eq!(*a as usize, i);
        }
    }

    #[test]
    fn mux_levels_are_the_address_bits() {
        assert_eq!(mux_levels(0b000), [false, false, false]);
        assert_eq!(mux_levels(0b101), [true, false, true]);
        assert_eq!(mux_levels(0b110), [false, true, true]);
        assert_eq!(mux_levels(0b111), [true, true, true]);
    }

    #[test]
    fn the_adc_spans_zero_to_the_reference() {
        assert_eq!(adc_volts(0), 0.0);
        assert!(close(adc_volts(4095), 3.3));
        assert!(close(adc_volts(60_000), 3.3));
    }

    #[test]
    fn the_bus_voltage_undoes_the_divider() {
        let raw = (3.9 / 13.9 * 6.0 / 3.3 * 4095.0) as u16;
        assert!(close(bus_voltage(raw), 6.0));
    }

    #[test]
    fn the_current_follows_the_shunt_and_never_goes_negative() {
        let volts = 0.02 + 69.0 * 0.003 * 1.5;
        let raw = (volts / 3.3 * 4095.0) as u16;
        assert!((current_amps(raw) - 1.5).abs() < 0.02);
        assert_eq!(current_amps(0), 0.0);
    }

    #[test]
    fn the_core_temperature_is_27_degrees_at_the_reference_voltage() {
        let raw = (0.706 / 3.3 * 4095.0) as u16;
        assert!((core_temperature_c(raw) - 27.0).abs() < 0.5);
    }

    #[test]
    fn readings_without_a_core_temperature_report_nan() {
        let r = readings([0; SENSOR_INPUTS], 0, 0, None);
        assert!(r.temperature.is_nan());
        assert_eq!(r.sensors, [0.0; SENSOR_INPUTS]);
    }

    #[test]
    fn readings_convert_every_channel() {
        let r = readings([4095; SENSOR_INPUTS], 2000, 1000, Some(876));
        assert!(r.sensors.iter().all(|v| close(*v, 3.3)));
        assert!(r.voltage > 0.0 && r.current >= 0.0);
        assert!(r.temperature.is_finite());
    }

    #[test]
    fn a_scan_visits_every_mux_address_in_order_then_reports_once() {
        let mut scanner = Scanner::new();
        let mut visited = [0u8; SCAN_STEPS];
        let mut reports = 0;
        for step in 0..SCAN_STEPS {
            visited[step] = scanner.address();
            if scanner.record(0, || 0).is_some() {
                reports += 1;
                assert_eq!(step, SCAN_STEPS - 1);
            }
        }
        assert_eq!(visited, [0, 1, 2, 3, 4, 5, 6, 7]);
        assert_eq!(reports, 1);
        assert_eq!(scanner.address(), 0);
    }

    #[test]
    fn each_raw_value_lands_on_its_own_channel_of_the_report() {
        let mut scanner = Scanner::new();
        let raws = [100, 200, 300, 400, 500, 600, 2000, 1000];
        let mut report = None;
        for raw in raws {
            report = scanner.record(raw, || 876);
        }
        let report = report.unwrap();
        assert_eq!(
            report.sensors,
            [100, 200, 300, 400, 500, 600].map(sensor_volts)
        );
        assert_eq!(report.voltage, bus_voltage(2000));
        assert_eq!(report.current, current_amps(1000));
        assert_eq!(report.temperature, core_temperature_c(876));
    }

    #[test]
    fn the_core_temperature_is_read_once_per_scan() {
        let mut scanner = Scanner::new();
        let mut reads = 0;
        for _ in 0..SCAN_STEPS * 2 {
            scanner.record(0, || {
                reads += 1;
                0
            });
        }
        assert_eq!(reads, 2);
    }
}
