use crate::frame::JointFrame;

const SAME_CLOCK_US: u64 = 1_000_000;

pub fn frame_for(
    order: &[String],
    names: &[String],
    positions: &[f64],
    measured: &[f32],
    t_us: u64,
    duration_ms: u16,
) -> Option<JointFrame> {
    let joints = order
        .iter()
        .enumerate()
        .map(|(i, joint)| {
            names
                .iter()
                .position(|name| name == joint)
                .and_then(|at| positions.get(at).map(|&p| p as f32))
                .or_else(|| measured.get(i).copied())
        })
        .collect::<Option<Vec<f32>>>()?;
    let usable = !joints.is_empty() && joints.iter().all(|j| j.is_finite());
    usable.then_some(JointFrame {
        seq: 0,
        t_us,
        duration_ms,
        joints,
    })
}

pub fn micros(sec: i32, nanosec: u32) -> u64 {
    u64::try_from(sec).unwrap_or(0) * 1_000_000 + u64::from(nanosec / 1_000)
}

/// The time an order was read, or 0 when it is not on the controllers' clock, as with a simulator's.
pub fn read_at(order_us: u64, state_us: u64) -> u64 {
    if order_us.abs_diff(state_us) < SAME_CLOCK_US {
        order_us
    } else {
        0
    }
}

pub fn duration_ms(sec: i32, nanosec: u32) -> u16 {
    let ms = i64::from(sec) * 1000 + i64::from(nanosec / 1_000_000);
    ms.clamp(0, i64::from(u16::MAX)) as u16
}
