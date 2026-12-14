//! Decisions of a `timer` unit, kept apart from the engine so they can be tested without a clock.

use std::time::Duration;

use lucyd_proto::{ActiveState, UnitKind};

use crate::fsm::State;
use crate::unit::TimerDef;

/// What a timer does to its target when it elapses.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Trigger {
    Start,
    /// A `oneshot` stays `active` once it has run: running it again means restarting it.
    Restart,
    /// The target is already running or going down: try again later.
    Skip,
}

/// Delay before the first trigger, from the moment the timer becomes active.
///
/// `on_active_sec` counts from now; the two `on_unit_*` keys count from the target's last change,
/// so they only apply when the target is already in the matching state.
pub fn initial(timer: &TimerDef, target: ActiveState) -> Option<Duration> {
    let from_target = match target {
        ActiveState::Active => timer.on_unit_active,
        ActiveState::Inactive | ActiveState::Failed => timer.on_unit_inactive,
        ActiveState::Activating | ActiveState::Deactivating => None,
    };
    [timer.on_active, from_target].into_iter().flatten().min()
}

/// Delay before the next attempt when the target was busy at the trigger.
pub fn retry(timer: &TimerDef) -> Option<Duration> {
    timer.on_unit_active.or(timer.on_unit_inactive)
}

pub fn trigger(kind: UnitKind, state: &State) -> Trigger {
    match (kind, state) {
        (_, State::Inactive | State::Failed { .. }) => Trigger::Start,
        (UnitKind::Oneshot, State::Active) => Trigger::Restart,
        _ => Trigger::Skip,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::name::UnitName;

    fn secs(n: u64) -> Option<Duration> {
        Some(Duration::from_secs(n))
    }

    fn timer(on_active: Option<u64>, active: Option<u64>, inactive: Option<u64>) -> TimerDef {
        TimerDef {
            unit: UnitName::parse("m.job").unwrap(),
            on_active: on_active.map(Duration::from_secs),
            on_unit_active: active.map(Duration::from_secs),
            on_unit_inactive: inactive.map(Duration::from_secs),
        }
    }

    #[test]
    fn on_active_counts_from_the_timer_whatever_the_target_does() {
        let t = timer(Some(5), None, None);
        for state in [
            ActiveState::Inactive,
            ActiveState::Active,
            ActiveState::Activating,
        ] {
            assert_eq!(initial(&t, state), secs(5));
        }
    }

    #[test]
    fn unit_keys_only_count_when_the_target_is_already_in_that_state() {
        let t = timer(None, Some(10), Some(20));
        assert_eq!(initial(&t, ActiveState::Active), secs(10));
        assert_eq!(initial(&t, ActiveState::Inactive), secs(20));
        assert_eq!(initial(&t, ActiveState::Failed), secs(20));
        assert_eq!(initial(&t, ActiveState::Activating), None);
    }

    #[test]
    fn the_earliest_candidate_wins() {
        let t = timer(Some(30), Some(10), None);
        assert_eq!(initial(&t, ActiveState::Active), secs(10));
        assert_eq!(initial(&t, ActiveState::Inactive), secs(30));
    }

    #[test]
    fn a_busy_target_is_retried_on_the_repeat_interval() {
        assert_eq!(retry(&timer(Some(1), Some(10), Some(20))), secs(10));
        assert_eq!(retry(&timer(Some(1), None, Some(20))), secs(20));
        assert_eq!(retry(&timer(Some(1), None, None)), None);
    }

    #[test]
    fn only_a_down_target_or_a_finished_oneshot_is_started_again() {
        let failed = State::Failed { reason: "x".into() };
        assert_eq!(trigger(UnitKind::Service, &State::Inactive), Trigger::Start);
        assert_eq!(trigger(UnitKind::Oneshot, &failed), Trigger::Start);
        assert_eq!(trigger(UnitKind::Oneshot, &State::Active), Trigger::Restart);
        assert_eq!(trigger(UnitKind::Service, &State::Active), Trigger::Skip);
        assert_eq!(
            trigger(UnitKind::Oneshot, &State::Activating),
            Trigger::Skip
        );
        assert_eq!(trigger(UnitKind::Target, &State::Active), Trigger::Skip);
    }
}
