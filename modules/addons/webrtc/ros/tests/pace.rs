use std::time::{Duration, Instant};

use lucy_webrtc::pace::Pace;

const MAX: u32 = 4_000_000;

fn after(start: Instant, ms: u64) -> Instant {
    start + Duration::from_millis(ms)
}

#[test]
fn the_video_leaves_room_for_resent_packets() {
    let now = Instant::now();
    let mut pace = Pace::new(1_000_000, MAX);
    assert!(!pace.network_allows(2_000_000, now));
    assert_eq!(pace.target_bps(now), 1_500_000);
    pace.network_allows(50_000_000, now);
    assert_eq!(pace.target_bps(now), MAX);
}

#[test]
fn a_sharp_drop_pauses_then_sends_carefully_then_normally() {
    let start = Instant::now();
    let mut pace = Pace::new(1_000_000, MAX);
    pace.network_allows(2_000_000, start);
    assert!(pace.network_allows(1_000_000, after(start, 500)));
    assert!(pace.paused(after(start, 600)));
    assert!(!pace.paused(after(start, 900)));
    assert_eq!(pace.target_bps(after(start, 900)), 450_000);
    assert_eq!(pace.target_bps(after(start, 3000)), 750_000);
    assert!(!pace.network_allows(950_000, after(start, 600)));
}

#[test]
fn a_slow_decline_or_a_drop_above_the_maximum_does_not_restart() {
    let start = Instant::now();
    let mut pace = Pace::new(1_000_000, MAX);
    for step in 0..10 {
        let estimate = 3_000_000 - step * 200_000;
        assert!(!pace.network_allows(estimate, after(start, u64::from(step) * 1000)));
    }
    let mut fast = Pace::new(1_000_000, MAX);
    fast.network_allows(90_000_000, start);
    assert!(!fast.network_allows(20_000_000, after(start, 100)));
}
