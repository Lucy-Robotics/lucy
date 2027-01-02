use std::collections::VecDeque;
use std::time::{Duration, Instant};

const MIN_BPS: u32 = 150_000;
const HEADROOM: f64 = 0.75;
const SHARP_DROP: f64 = 0.7;
const DROP_WINDOW: Duration = Duration::from_millis(1500);
const PAUSE: Duration = Duration::from_millis(300);
const CAREFUL: Duration = Duration::from_secs(2);
const CAREFUL_SHARE: f64 = 0.6;

pub struct Pace {
    max_bps: u32,
    estimate: u32,
    recent: VecDeque<(Instant, u32)>,
    restarted: Option<Instant>,
}

impl Pace {
    pub fn new(start_bps: u32, max_bps: u32) -> Self {
        Self {
            max_bps,
            estimate: start_bps,
            recent: VecDeque::new(),
            restarted: None,
        }
    }

    pub fn network_allows(&mut self, estimate: u32, now: Instant) -> bool {
        self.estimate = estimate;
        self.recent
            .retain(|(at, _)| now.duration_since(*at) <= DROP_WINDOW);
        let peak = self.recent.iter().map(|(_, bps)| *bps).max();
        self.recent.push_back((now, estimate));
        let peak = peak.unwrap_or(estimate).min(self.ceiling());
        let dropped = f64::from(estimate) < f64::from(peak) * SHARP_DROP;
        if dropped {
            self.recent.clear();
            self.recent.push_back((now, estimate));
            self.restarted = Some(now);
        }
        dropped
    }

    pub fn paused(&self, now: Instant) -> bool {
        self.since_restart(now).is_some_and(|since| since < PAUSE)
    }

    pub fn target_bps(&self, now: Instant) -> u32 {
        let careful = self.since_restart(now).is_some_and(|since| since < CAREFUL);
        let share = if careful { CAREFUL_SHARE } else { 1.0 };
        let bps = f64::from(self.estimate) * HEADROOM * share;
        (bps as u32).clamp(MIN_BPS, self.max_bps)
    }

    fn since_restart(&self, now: Instant) -> Option<Duration> {
        self.restarted.map(|at| now.duration_since(at))
    }

    fn ceiling(&self) -> u32 {
        (f64::from(self.max_bps) / HEADROOM) as u32
    }
}
