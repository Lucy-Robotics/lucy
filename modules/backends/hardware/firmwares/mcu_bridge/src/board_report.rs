use std::time::{Duration, Instant};

use communication::{Body, Capabilities, Telemetry};

const TELEMETRY_EVERY: Duration = Duration::from_secs(5);

pub struct BoardReport {
    capabilities: Option<Capabilities>,
    last_telemetry: Option<Instant>,
}

impl BoardReport {
    pub fn new() -> Self {
        Self {
            capabilities: None,
            last_telemetry: None,
        }
    }

    pub fn observe<const N: usize>(&mut self, body: &Body<N>, now: Instant) -> Option<String> {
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
