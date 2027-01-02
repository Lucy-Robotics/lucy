use feetech::feetech::{FeetechBusConfig, FeetechServoConfig};

pub fn with_servo_args(
    mut bus: FeetechBusConfig<6>,
    args: impl Iterator<Item = String>,
) -> Result<FeetechBusConfig<6>, String> {
    for arg in args {
        apply(&mut bus, &arg).map_err(|reason| format!("{arg}: {reason}"))?;
    }
    Ok(bus)
}

fn apply(bus: &mut FeetechBusConfig<6>, arg: &str) -> Result<(), String> {
    let (id, values) = arg
        .strip_prefix("servo=")
        .and_then(|rest| rest.split_once(','))
        .ok_or("expected servo=<id>,<key>=<value>,...")?;
    let servo = bus
        .servos
        .iter_mut()
        .find(|servo| servo.id.to_string() == id)
        .ok_or("no such servo on this bus")?;
    *servo = FeetechServoConfig {
        torque: positive(values, "stall_torque_nm")?,
        stall_current: positive(values, "stall_current_a")?,
        no_load_current: positive(values, "no_load_current_a")?,
        current_lsb: positive(values, "current_lsb_a")?,
        ..*servo
    };
    Ok(())
}

fn positive(values: &str, key: &str) -> Result<f32, String> {
    values
        .split(',')
        .filter_map(|pair| pair.split_once('='))
        .find(|(name, _)| *name == key)
        .and_then(|(_, value)| value.parse::<f32>().ok())
        .filter(|value| value.is_finite() && *value > 0.0)
        .ok_or_else(|| format!("{key} must be a positive number"))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::FEETECH_0;

    const SERVO_2_AT_7V4: &str = "servo=2,stall_torque_nm=1.91,stall_current_a=2.5,no_load_current_a=0.15,current_lsb_a=0.0065";

    fn parse(args: &[&str]) -> Result<FeetechBusConfig<6>, String> {
        with_servo_args(FEETECH_0, args.iter().map(|arg| arg.to_string()))
    }

    #[test]
    fn without_arguments_the_built_in_servos_are_kept() {
        assert_eq!(parse(&[]), Ok(FEETECH_0));
    }

    #[test]
    fn an_argument_changes_the_electrical_values_of_its_servo_only() {
        let bus = parse(&[SERVO_2_AT_7V4]).unwrap();
        let expected = FeetechServoConfig {
            torque: 1.91,
            stall_current: 2.5,
            no_load_current: 0.15,
            ..FEETECH_0.servos[1]
        };
        assert_eq!(bus.servos[1], expected);
        assert_eq!(bus.servos[0], FEETECH_0.servos[0]);
        assert_eq!(bus.servos[2..], FEETECH_0.servos[2..]);
    }

    #[test]
    fn a_wrong_argument_is_refused_and_named() {
        for (from, to) in [
            ("servo=2", "servo=9"),
            ("servo=2,", ""),
            ("stall_torque_nm=1.91", "stall_torque_nm=x"),
            ("stall_current_a=2.5", "stall_current_a=0"),
            ("current_lsb_a=0.0065", "current_lsb_a=inf"),
            (",no_load_current_a=0.15", ""),
        ] {
            let wrong = SERVO_2_AT_7V4.replace(from, to);
            let error = parse(&[&wrong]).unwrap_err();
            assert!(error.starts_with(&wrong), "{error}");
        }
    }
}
