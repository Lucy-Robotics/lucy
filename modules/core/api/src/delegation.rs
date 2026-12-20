use crate::frame::JointFrame;

pub fn frame_for(
    order: &[String],
    names: &[String],
    positions: &[f64],
    measured: &[f32],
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
        t_us: 0,
        duration_ms,
        joints,
    })
}

pub fn duration_ms(sec: i32, nanosec: u32) -> u16 {
    let ms = i64::from(sec) * 1000 + i64::from(nanosec / 1_000_000);
    ms.clamp(0, i64::from(u16::MAX)) as u16
}
