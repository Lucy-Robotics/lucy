use std::time::{Duration, Instant};

use communication::{Body, Capabilities, SENSOR_INPUTS, Telemetry};
use firmware_core::data::SHM_SENSOR_VALUES;

const TELEMETRY_EVERY: Duration = Duration::from_secs(5);

pub struct BoardReport {
    capabilities: Option<Capabilities>,
    last_telemetry: Option<Instant>,
    latest: Option<Telemetry>,
}

const _: () = assert!(SHM_SENSOR_VALUES == SENSOR_INPUTS + 3);

pub fn shm_values(telemetry: &Telemetry) -> [f32; SHM_SENSOR_VALUES] {
    let mut values = [0.0; SHM_SENSOR_VALUES];
    values[..SENSOR_INPUTS].copy_from_slice(&telemetry.sensors);
    values[SENSOR_INPUTS] = telemetry.voltage;
    values[SENSOR_INPUTS + 1] = telemetry.current;
    values[SENSOR_INPUTS + 2] = telemetry.temperature;
    values
}

impl BoardReport {
    pub fn new() -> Self {
        Self {
            capabilities: None,
            last_telemetry: None,
            latest: None,
        }
    }

    pub fn take_telemetry(&mut self) -> Option<Telemetry> {
        self.latest.take()
    }

    pub fn observe<const N: usize>(&mut self, body: &Body<N>, now: Instant) -> Option<String> {
        if let Body::Telemetry(telemetry) = body {
            self.latest = Some(*telemetry);
        }
        match body {
            Body::Hello(capabilities) if self.capabilities != Some(*capabilities) => {
                self.capabilities = Some(*capabilities);
                Some(describe_capabilities(capabilities))
            }
            Body::Telemetry(telemetry)
                if self
                    .last_telemetry
                    .is_none_or(|t| now.duration_since(t) >= TELEMETRY_EVERY) =>
            {
                self.last_telemetry = Some(now);
                Some(describe_telemetry(telemetry))
            }
            _ => None,
        }
    }
}

fn describe_capabilities(capabilities: &Capabilities) -> String {
    format!(
        "reports {} PWM channels, {} I2C channels, {} sensor inputs",
        capabilities.pwm_channels, capabilities.i2c_channels, capabilities.sensor_inputs
    )
}

fn describe_telemetry(telemetry: &Telemetry) -> String {
    let sensors: Vec<String> = telemetry
        .sensors
        .iter()
        .map(|v| format!("{v:.2}"))
        .collect();
    format!(
        "supply {:.2} V, {:.2} A, core {:.1} C, sensors [{}] V",
        telemetry.voltage,
        telemetry.current,
        telemetry.temperature,
        sensors.join(", ")
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use communication::{JointStates, SENSOR_INPUTS};

    fn telemetry(voltage: f32) -> Body<1> {
        Body::Telemetry(Telemetry {
            sensors: [0.5; SENSOR_INPUTS],
            voltage,
            current: 0.4,
            temperature: 31.25,
        })
    }

    fn hello(pwm_channels: u8) -> Body<1> {
        Body::Hello(Capabilities {
            pwm_channels,
            i2c_channels: 16,
            sensor_inputs: 6,
        })
    }

    #[test]
    fn a_new_capability_report_is_logged_once() {
        let mut report = BoardReport::new();
        let now = Instant::now();
        let line = report.observe(&hello(16), now).unwrap();
        assert_eq!(
            line,
            "reports 16 PWM channels, 16 I2C channels, 6 sensor inputs"
        );
        assert_eq!(report.observe(&hello(16), now), None);
    }

    #[test]
    fn a_changed_capability_report_is_logged_again() {
        let mut report = BoardReport::new();
        let now = Instant::now();
        report.observe(&hello(16), now);
        assert!(report.observe(&hello(8), now).is_some());
    }

    #[test]
    fn telemetry_is_logged_at_most_every_five_seconds() {
        let mut report = BoardReport::new();
        let start = Instant::now();
        let first = report.observe(&telemetry(6.0), start).unwrap();
        assert_eq!(
            first,
            "supply 6.00 V, 0.40 A, core 31.2 C, sensors [0.50, 0.50, 0.50, 0.50, 0.50, 0.50] V"
        );
        assert_eq!(
            report.observe(&telemetry(6.1), start + Duration::from_secs(4)),
            None
        );
        assert!(
            report
                .observe(&telemetry(6.2), start + Duration::from_secs(5))
                .is_some()
        );
    }

    #[test]
    fn the_latest_telemetry_is_kept_until_taken_even_when_not_logged() {
        let mut report = BoardReport::new();
        let start = Instant::now();
        report.observe(&telemetry(6.0), start);
        report.observe(&telemetry(6.5), start + Duration::from_secs(1));
        assert_eq!(report.take_telemetry().unwrap().voltage, 6.5);
        assert_eq!(report.take_telemetry(), None);
    }

    #[test]
    fn the_shared_block_holds_the_inputs_then_voltage_current_and_temperature() {
        let values = shm_values(&Telemetry {
            sensors: [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            voltage: 7.0,
            current: 8.0,
            temperature: 9.0,
        });
        assert_eq!(values, [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]);
    }

    #[test]
    fn state_frames_are_not_reported() {
        let mut report = BoardReport::new();
        let body = Body::<1>::State(JointStates::default());
        assert_eq!(report.observe(&body, Instant::now()), None);
    }

    #[test]
    fn an_unplugged_sensor_input_is_shown_as_nan() {
        let line = describe_telemetry(&Telemetry::default());
        assert!(line.contains("NaN"));
    }
}
