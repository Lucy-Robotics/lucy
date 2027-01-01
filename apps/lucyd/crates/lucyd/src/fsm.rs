use lucyd_proto::{ActiveState, UnitKind};

use crate::spec::RestartPolicy;

const NOT_READY: &str = "not ready before its timeout";

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum State {
    Inactive,
    Activating,
    Active,
    Deactivating { failure: Option<String> },
    AutoRestart,
    Failed { reason: String },
}

#[derive(Clone, Copy, Debug)]
pub struct Profile {
    pub kind: UnitKind,
    pub has_ready_probe: bool,
    pub restart: RestartPolicy,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Exit {
    Code(i32),
    Signal,
}

impl Exit {
    pub fn success(&self) -> bool {
        matches!(self, Exit::Code(0))
    }

    pub fn describe(&self) -> String {
        match self {
            Exit::Code(code) => format!("exited with code {code}"),
            Exit::Signal => "killed by a signal".to_string(),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Event {
    Start,
    Spawned,
    SpawnFailed(String),
    Ready,
    ReadyTimeout,
    Exited(Exit),
    Stop {
        failure: Option<String>,
    },
    StopTimeout,
    RestartTimer,
    DependencyFailed(String),
    /// A timer's delay elapsed.
    Elapsed,
    /// The unit a timer starts became active.
    TargetActive,
    /// The unit a timer starts went down, cleanly or not.
    TargetInactive,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action {
    Spawn,
    StartReadyProbe,
    Terminate,
    ArmStopTimer,
    Kill,
    ArmRestartTimer,
    ArmInitial,
    ArmAfterActive,
    ArmAfterInactive,
    Disarm,
    Fire,
}

impl State {
    pub fn public(&self) -> ActiveState {
        match self {
            State::Inactive => ActiveState::Inactive,
            State::Activating | State::AutoRestart => ActiveState::Activating,
            State::Active => ActiveState::Active,
            State::Deactivating { .. } => ActiveState::Deactivating,
            State::Failed { .. } => ActiveState::Failed,
        }
    }

    pub fn is_down(&self) -> bool {
        matches!(self, State::Inactive | State::Failed { .. })
    }

    pub fn reason(&self) -> Option<&str> {
        match self {
            State::Failed { reason } => Some(reason),
            State::Deactivating { failure } => failure.as_deref(),
            _ => None,
        }
    }
}

pub fn transition(state: &State, profile: &Profile, event: Event) -> (State, Vec<Action>) {
    if let (
        State::Inactive | State::Failed { .. } | State::AutoRestart,
        Event::DependencyFailed(reason),
    ) = (state, &event)
    {
        return (
            State::Failed {
                reason: reason.clone(),
            },
            vec![],
        );
    }
    if profile.kind == UnitKind::Target {
        return target_transition(state, event);
    }
    if profile.kind == UnitKind::Timer {
        return timer_transition(state, event);
    }
    let oneshot = profile.kind == UnitKind::Oneshot;
    match (state, event) {
        (State::Inactive | State::Failed { .. } | State::AutoRestart, Event::Start) => {
            (State::Activating, vec![Action::Spawn])
        }
        (State::AutoRestart, Event::RestartTimer) => (State::Activating, vec![Action::Spawn]),
        (State::AutoRestart, Event::Stop { failure }) => (settled(failure), vec![]),
        (State::AutoRestart, Event::ReadyTimeout) => (settled(Some(NOT_READY.into())), vec![]),

        (State::Activating, Event::SpawnFailed(reason)) => (State::Failed { reason }, vec![]),
        (State::Activating, Event::Spawned) if oneshot => (State::Activating, vec![]),
        (State::Activating, Event::Spawned) if profile.has_ready_probe => {
            (State::Activating, vec![Action::StartReadyProbe])
        }
        (State::Activating, Event::Spawned) => (State::Active, vec![]),
        (State::Activating, Event::Ready) if !oneshot => (State::Active, vec![]),
        (State::Activating, Event::ReadyTimeout) if !oneshot => terminate(Some(NOT_READY.into())),
        (State::Activating, Event::Exited(exit)) if oneshot && exit.success() => {
            (State::Active, vec![])
        }
        (State::Activating, Event::Exited(exit)) => after_exit(profile.restart, exit),
        (State::Active, Event::Exited(exit)) if !oneshot => after_exit(profile.restart, exit),
        (State::Activating, Event::Stop { failure }) => terminate(failure),
        (State::Active, Event::Stop { failure }) if oneshot => (settled(failure), vec![]),
        (State::Active, Event::Stop { failure }) => terminate(failure),

        (State::Deactivating { failure }, Event::Exited(_)) => (settled(failure.clone()), vec![]),
        (State::Deactivating { .. }, Event::StopTimeout) => (state.clone(), vec![Action::Kill]),

        (State::Failed { .. }, Event::Stop { .. }) => (State::Inactive, vec![]),
        (current, _) => (current.clone(), vec![]),
    }
}

fn target_transition(state: &State, event: Event) -> (State, Vec<Action>) {
    match (state, event) {
        (State::Inactive | State::Failed { .. }, Event::Start) => (State::Active, vec![]),
        (State::Active | State::Failed { .. }, Event::Stop { failure }) => {
            (settled(failure), vec![])
        }
        (current, _) => (current.clone(), vec![]),
    }
}

fn timer_transition(state: &State, event: Event) -> (State, Vec<Action>) {
    match (state, event) {
        (State::Inactive | State::Failed { .. }, Event::Start) => {
            (State::Active, vec![Action::ArmInitial])
        }
        (State::Active | State::Failed { .. }, Event::Stop { failure }) => {
            (settled(failure), vec![Action::Disarm])
        }
        (State::Active, Event::Elapsed) => (State::Active, vec![Action::Fire]),
        (State::Active, Event::TargetActive) => (State::Active, vec![Action::ArmAfterActive]),
        (State::Active, Event::TargetInactive) => (State::Active, vec![Action::ArmAfterInactive]),
        (current, _) => (current.clone(), vec![]),
    }
}

fn terminate(failure: Option<String>) -> (State, Vec<Action>) {
    (
        State::Deactivating { failure },
        vec![Action::Terminate, Action::ArmStopTimer],
    )
}

fn settled(failure: Option<String>) -> State {
    match failure {
        Some(reason) => State::Failed { reason },
        None => State::Inactive,
    }
}

fn after_exit(restart: RestartPolicy, exit: Exit) -> (State, Vec<Action>) {
    let restarts = match restart {
        RestartPolicy::Always => true,
        RestartPolicy::OnFailure => !exit.success(),
        RestartPolicy::No => false,
    };
    if restarts {
        (State::AutoRestart, vec![Action::ArmRestartTimer])
    } else if exit.success() {
        (State::Inactive, vec![])
    } else {
        (
            State::Failed {
                reason: exit.describe(),
            },
            vec![],
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn profile(kind: UnitKind) -> Profile {
        Profile {
            kind,
            has_ready_probe: false,
            restart: RestartPolicy::No,
        }
    }

    fn run(profile: &Profile, events: Vec<Event>) -> (State, Vec<Action>) {
        events
            .into_iter()
            .fold((State::Inactive, vec![]), |(state, _), event| {
                transition(&state, profile, event)
            })
    }

    #[test]
    fn service_is_active_once_spawned_without_a_probe() {
        let (state, actions) =
            transition(&State::Inactive, &profile(UnitKind::Service), Event::Start);
        assert_eq!(
            (state.clone(), actions),
            (State::Activating, vec![Action::Spawn])
        );
        assert_eq!(
            transition(&state, &profile(UnitKind::Service), Event::Spawned).0,
            State::Active
        );
    }

    #[test]
    fn service_with_probe_waits_for_ready() {
        let probed = Profile {
            has_ready_probe: true,
            ..profile(UnitKind::Service)
        };
        let (state, actions) = run(&probed, vec![Event::Start, Event::Spawned]);
        assert_eq!(
            (state.clone(), actions),
            (State::Activating, vec![Action::StartReadyProbe])
        );
        assert_eq!(transition(&state, &probed, Event::Ready).0, State::Active);
    }

    #[test]
    fn ready_timeout_terminates_as_a_failure() {
        let probed = Profile {
            has_ready_probe: true,
            ..profile(UnitKind::Service)
        };
        let (state, actions) = run(
            &probed,
            vec![Event::Start, Event::Spawned, Event::ReadyTimeout],
        );
        assert!(matches!(state, State::Deactivating { failure: Some(_) }));
        assert_eq!(actions, vec![Action::Terminate, Action::ArmStopTimer]);
        let (state, _) = transition(&state, &probed, Event::Exited(Exit::Signal));
        assert_eq!(state.public(), ActiveState::Failed);
    }

    #[test]
    fn oneshot_stays_active_after_a_clean_exit() {
        let oneshot = profile(UnitKind::Oneshot);
        let (state, _) = run(&oneshot, vec![Event::Start, Event::Spawned]);
        assert_eq!(state, State::Activating);
        let (state, _) = transition(&state, &oneshot, Event::Exited(Exit::Code(0)));
        assert_eq!(state, State::Active);
        assert_eq!(
            transition(&state, &oneshot, Event::Stop { failure: None }),
            (State::Inactive, vec![])
        );
    }

    #[test]
    fn oneshot_fails_on_a_nonzero_exit() {
        let (state, _) = run(
            &profile(UnitKind::Oneshot),
            vec![Event::Start, Event::Spawned, Event::Exited(Exit::Code(2))],
        );
        assert_eq!(
            state,
            State::Failed {
                reason: "exited with code 2".into()
            }
        );
    }

    #[test]
    fn spawn_failure_fails_the_unit() {
        let (state, _) = run(
            &profile(UnitKind::Service),
            vec![Event::Start, Event::SpawnFailed("no such file".into())],
        );
        assert_eq!(state.reason(), Some("no such file"));
    }

    #[test]
    fn stop_terminates_then_kills_on_timeout() {
        let service = profile(UnitKind::Service);
        let (state, actions) = run(
            &service,
            vec![Event::Start, Event::Spawned, Event::Stop { failure: None }],
        );
        assert_eq!(actions, vec![Action::Terminate, Action::ArmStopTimer]);
        let (state, actions) = transition(&state, &service, Event::StopTimeout);
        assert_eq!(actions, vec![Action::Kill]);
        assert_eq!(
            transition(&state, &service, Event::Exited(Exit::Signal)).0,
            State::Inactive
        );
    }

    #[test]
    fn stop_for_a_failed_dependency_ends_failed() {
        let (state, _) = run(
            &profile(UnitKind::Service),
            vec![
                Event::Start,
                Event::Spawned,
                Event::Stop {
                    failure: Some("dependency core.a failed".into()),
                },
                Event::Exited(Exit::Signal),
            ],
        );
        assert_eq!(state.reason(), Some("dependency core.a failed"));
    }

    #[test]
    fn unexpected_exit_restarts_under_on_failure() {
        let restarting = Profile {
            restart: RestartPolicy::OnFailure,
            ..profile(UnitKind::Service)
        };
        let (state, actions) = run(
            &restarting,
            vec![Event::Start, Event::Spawned, Event::Exited(Exit::Code(1))],
        );
        assert_eq!(
            (state.clone(), actions),
            (State::AutoRestart, vec![Action::ArmRestartTimer])
        );
        assert_eq!(
            transition(&state, &restarting, Event::RestartTimer),
            (State::Activating, vec![Action::Spawn])
        );
        let (clean, _) = run(
            &restarting,
            vec![Event::Start, Event::Spawned, Event::Exited(Exit::Code(0))],
        );
        assert_eq!(clean, State::Inactive);
    }

    #[test]
    fn stop_during_auto_restart_cancels_it() {
        let restarting = Profile {
            restart: RestartPolicy::Always,
            ..profile(UnitKind::Service)
        };
        let (state, _) = run(
            &restarting,
            vec![Event::Start, Event::Spawned, Event::Exited(Exit::Code(0))],
        );
        assert_eq!(state, State::AutoRestart);
        let (state, _) = transition(&state, &restarting, Event::Stop { failure: None });
        assert_eq!(state, State::Inactive);
        assert_eq!(
            transition(&state, &restarting, Event::RestartTimer).0,
            State::Inactive
        );
    }

    #[test]
    fn losing_a_dependency_during_auto_restart_leaves_it_failed() {
        let restarting = Profile {
            restart: RestartPolicy::OnFailure,
            ..profile(UnitKind::Service)
        };
        let (state, _) = run(
            &restarting,
            vec![Event::Start, Event::Spawned, Event::Exited(Exit::Code(1))],
        );
        assert_eq!(state, State::AutoRestart);
        let reason = "dependency core.a failed".to_string();
        let stop = Event::Stop {
            failure: Some(reason.clone()),
        };
        assert_eq!(
            transition(&state, &restarting, stop),
            (State::Failed { reason }, vec![])
        );
    }

    #[test]
    fn target_has_no_process() {
        let target = profile(UnitKind::Target);
        let (state, actions) = transition(&State::Inactive, &target, Event::Start);
        assert_eq!((state.clone(), actions), (State::Active, vec![]));
        assert_eq!(
            transition(&state, &target, Event::Stop { failure: None }).0,
            State::Inactive
        );
    }

    #[test]
    fn timer_arms_on_start_and_fires_when_it_elapses() {
        let timer = profile(UnitKind::Timer);
        let (state, actions) = transition(&State::Inactive, &timer, Event::Start);
        assert_eq!(
            (state.clone(), actions),
            (State::Active, vec![Action::ArmInitial])
        );
        assert_eq!(
            transition(&state, &timer, Event::Elapsed),
            (State::Active, vec![Action::Fire])
        );
        assert_eq!(
            transition(&state, &timer, Event::TargetActive),
            (State::Active, vec![Action::ArmAfterActive])
        );
        assert_eq!(
            transition(&state, &timer, Event::TargetInactive),
            (State::Active, vec![Action::ArmAfterInactive])
        );
    }

    #[test]
    fn stopped_timer_disarms_and_ignores_the_target() {
        let timer = profile(UnitKind::Timer);
        let (state, actions) = transition(&State::Active, &timer, Event::Stop { failure: None });
        assert_eq!(
            (state.clone(), actions),
            (State::Inactive, vec![Action::Disarm])
        );
        for event in [Event::Elapsed, Event::TargetActive, Event::TargetInactive] {
            assert_eq!(transition(&state, &timer, event), (State::Inactive, vec![]));
        }
    }

    #[test]
    fn failed_unit_can_start_again() {
        let failed = State::Failed { reason: "x".into() };
        assert_eq!(
            transition(&failed, &profile(UnitKind::Service), Event::Start),
            (State::Activating, vec![Action::Spawn])
        );
    }

    #[test]
    fn dependency_failure_marks_a_down_unit_failed_only() {
        let failure = || Event::DependencyFailed("dependency core.a failed".into());
        for kind in [UnitKind::Service, UnitKind::Target, UnitKind::Timer] {
            let (state, actions) = transition(&State::Inactive, &profile(kind), failure());
            assert_eq!(state.reason(), Some("dependency core.a failed"));
            assert!(actions.is_empty());
        }
        assert_eq!(
            transition(&State::Active, &profile(UnitKind::Service), failure()).0,
            State::Active
        );
    }

    #[test]
    fn stale_events_leave_the_state_alone() {
        let service = profile(UnitKind::Service);
        assert_eq!(
            transition(&State::Inactive, &service, Event::StopTimeout),
            (State::Inactive, vec![])
        );
        assert_eq!(
            transition(&State::Active, &service, Event::Start),
            (State::Active, vec![])
        );
        assert_eq!(
            transition(&State::Active, &service, Event::Ready),
            (State::Active, vec![])
        );
    }
}
