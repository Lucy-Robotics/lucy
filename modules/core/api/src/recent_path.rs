use std::collections::VecDeque;

use crate::frame::JointFrame;

const KEPT: usize = 4;
const GAP_US: u64 = 50_000;

/// The last orders with the time each was read. Sent together, they let a controller follow the
/// path itself: from the newest order alone, its steps turn uneven whenever one comes late.
#[derive(Default)]
pub struct RecentPath(VecDeque<JointFrame>);

impl RecentPath {
    pub fn push(&mut self, frame: JointFrame) {
        if !self.0.back().is_some_and(|last| continues(last, &frame)) {
            self.0.clear();
        }
        if self.0.len() == KEPT {
            self.0.pop_front();
        }
        self.0.push_back(frame);
    }

    /// Microseconds between the oldest order and each one, with its joints.
    pub fn points(&self) -> impl Iterator<Item = (u64, &[f32])> {
        let start = self.start_us();
        self.0.iter().map(move |f| (f.t_us - start, &f.joints[..]))
    }

    pub fn start_us(&self) -> u64 {
        self.0.front().map_or(0, |f| f.t_us)
    }
}

fn continues(last: &JointFrame, next: &JointFrame) -> bool {
    last.t_us > 0
        && next.t_us > last.t_us
        && next.t_us - last.t_us < GAP_US
        && next.duration_ms == last.duration_ms
        && next.joints.len() == last.joints.len()
}
