use lucyd_proto::UnitKind::{Oneshot, Service, Target};

use crate::fsm::State;
use crate::plan::{running_dependents, stop_set};
use crate::testing::{unit, Sim};

fn emulator() -> Sim {
    Sim::new(vec![
        unit("core.xacro@r", Oneshot).before(&["core.rsp@r"]),
        unit("core.rsp@r", Service),
        unit("core.jsp@r", Service).after(&["core.rsp@r"]),
        unit("core.bridge", Service),
        unit("core.emulator@r", Target).requires(&[
            "core.xacro@r",
            "core.rsp@r",
            "core.jsp@r",
            "core.bridge",
        ]),
    ])
}

fn start_all(sim: &mut Sim, units: &[&str]) {
    for unit in units {
        sim.scheduler.start(unit);
    }
    sim.settle();
}

const EMULATOR: [&str; 5] = [
    "core.emulator@r",
    "core.xacro@r",
    "core.rsp@r",
    "core.jsp@r",
    "core.bridge",
];

#[test]
fn start_follows_before_and_after_ordering() {
    let mut sim = emulator();
    start_all(&mut sim, &EMULATOR);
    assert_eq!(sim.started, ["core.bridge", "core.xacro@r"]);
    assert_eq!(*sim.state("core.emulator@r"), State::Inactive);

    sim.finish_oneshot("core.xacro@r", 0);
    assert_eq!(
        sim.started,
        [
            "core.bridge",
            "core.xacro@r",
            "core.rsp@r",
            "core.jsp@r",
            "core.emulator@r"
        ]
    );
    assert_eq!(*sim.state("core.emulator@r"), State::Active);
    assert!(sim.scheduler.is_idle());
}

#[test]
fn failed_predecessor_still_releases_ordering_but_fails_requirers() {
    let mut sim = emulator();
    start_all(&mut sim, &EMULATOR);
    sim.finish_oneshot("core.xacro@r", 1);
    assert_eq!(*sim.state("core.rsp@r"), State::Active);
    assert_eq!(
        sim.state("core.emulator@r").reason(),
        Some("dependency core.xacro@r failed")
    );
    assert!(sim.scheduler.is_idle());
}

#[test]
fn wanted_failure_is_tolerated() {
    let mut sim = Sim::new(vec![
        unit("m.extra", Oneshot),
        unit("m.main", Service),
        unit("m.all", Target)
            .requires(&["m.main"])
            .wants(&["m.extra"]),
    ]);
    start_all(&mut sim, &["m.all", "m.main", "m.extra"]);
    sim.finish_oneshot("m.extra", 3);
    assert_eq!(*sim.state("m.all"), State::Active);
}

#[test]
fn losing_a_required_unit_stops_its_dependents_as_failed() {
    let mut sim = Sim::new(vec![
        unit("m.base", Service),
        unit("m.user", Service)
            .requires(&["m.base"])
            .after(&["m.base"]),
        unit("m.free", Service),
    ]);
    start_all(&mut sim, &["m.base", "m.user", "m.free"]);
    sim.set_state(
        "m.base",
        State::Failed {
            reason: "crash".into(),
        },
    );
    sim.settle();
    assert_eq!(
        sim.state("m.user").reason(),
        Some("dependency m.base failed")
    );
    assert_eq!(*sim.state("m.free"), State::Active);
}

#[test]
fn stop_runs_in_reverse_order() {
    let mut sim = emulator();
    start_all(&mut sim, &EMULATOR);
    sim.finish_oneshot("core.xacro@r", 0);
    let set = stop_set("core.emulator@r", &sim.world());
    assert_eq!(set.len(), 5);
    for unit in &set {
        sim.scheduler.stop(unit, None);
    }
    sim.settle();
    let position = |unit: &str| sim.stopped.iter().position(|u| u == unit).unwrap();
    assert!(position("core.jsp@r") < position("core.rsp@r"));
    assert!(position("core.emulator@r") < position("core.rsp@r"));
    assert!(sim.states.values().all(|state| *state == State::Inactive));
}

#[test]
fn stopping_a_target_keeps_members_another_unit_needs() {
    let mut sim = Sim::new(vec![
        unit("m.shared", Service),
        unit("m.own", Service),
        unit("m.a", Target).requires(&["m.shared", "m.own"]),
        unit("m.b", Target).requires(&["m.shared"]),
    ]);
    start_all(&mut sim, &["m.a", "m.b", "m.shared", "m.own"]);
    let set = stop_set("m.a", &sim.world());
    assert_eq!(set.into_iter().collect::<Vec<_>>(), ["m.a", "m.own"]);
}

#[test]
fn restart_stops_dependents_first_and_brings_them_back() {
    let mut sim = Sim::new(vec![
        unit("m.base", Service),
        unit("m.user", Service)
            .requires(&["m.base"])
            .after(&["m.base"]),
    ]);
    start_all(&mut sim, &["m.base", "m.user"]);
    sim.started.clear();
    for unit in running_dependents("m.base", &sim.world()) {
        sim.scheduler.restart(&unit);
    }
    sim.settle();
    assert_eq!(sim.stopped, ["m.user", "m.base"]);
    assert_eq!(sim.started, ["m.base", "m.user"]);
    assert_eq!(*sim.state("m.user"), State::Active);
}

#[test]
fn stopping_a_failed_unit_clears_it() {
    let mut sim = Sim::new(vec![unit("m.a", Service)]);
    sim.set_state("m.a", State::Failed { reason: "x".into() });
    sim.scheduler.stop("m.a", None);
    sim.settle();
    assert_eq!(*sim.state("m.a"), State::Inactive);
}

#[test]
fn start_while_deactivating_waits_for_the_stop() {
    let mut sim = Sim::new(vec![unit("m.a", Service)]);
    sim.set_state("m.a", State::Deactivating { failure: None });
    sim.scheduler.start("m.a");
    sim.settle();
    assert!(sim.started.is_empty());
    sim.set_state("m.a", State::Inactive);
    sim.settle();
    assert_eq!(sim.started, ["m.a"]);
}
