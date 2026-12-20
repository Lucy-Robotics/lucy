use lucy_api::frame::JointFrame;
use lucy_api::recent_path::RecentPath;

fn order(t_us: u64, duration_ms: u16) -> JointFrame {
    JointFrame {
        seq: 0,
        t_us,
        duration_ms,
        joints: vec![t_us as f32],
    }
}

fn times_after(orders: &[(u64, u16)]) -> (u64, Vec<u64>) {
    let mut path = RecentPath::default();
    for &(t_us, duration_ms) in orders {
        path.push(order(t_us, duration_ms));
    }
    (path.start_us(), path.points().map(|(at, _)| at).collect())
}

#[test]
fn the_last_four_orders_are_kept_with_the_time_between_them() {
    let orders = [10_000, 20_000, 31_000, 40_000, 50_000].map(|t| (t, 25));
    assert_eq!(
        times_after(&orders),
        (20_000, vec![0, 11_000, 20_000, 30_000])
    );
}

#[test]
fn an_order_without_a_time_stands_alone() {
    assert_eq!(times_after(&[(10_000, 25), (0, 25)]), (0, vec![0]));
    assert_eq!(times_after(&[(0, 25), (0, 25)]), (0, vec![0]));
    assert_eq!(times_after(&[(0, 25), (10_000, 25)]), (10_000, vec![0]));
}

#[test]
fn a_pause_an_older_order_or_another_pace_starts_a_new_path() {
    assert_eq!(
        times_after(&[(10_000, 25), (60_000, 25)]),
        (60_000, vec![0])
    );
    assert_eq!(
        times_after(&[(20_000, 25), (10_000, 25)]),
        (10_000, vec![0])
    );
    assert_eq!(
        times_after(&[(10_000, 900), (20_000, 25)]),
        (20_000, vec![0])
    );
}
