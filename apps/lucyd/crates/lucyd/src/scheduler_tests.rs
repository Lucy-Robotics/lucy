use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

use lucyd_proto::address::catalog_file;
use lucyd_proto::UnitKind::{Oneshot, Service, Target};

use crate::fsm::{Event, Exit, State};
use crate::name::UnitName;
use crate::plan::{restart_set, running_dependents, stop_set};
use crate::registry::Registry;
use crate::testing::{unit, Sim};
use tempfile::TempDir;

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
fn a_crashed_unit_that_restarts_replays_what_required_it() {
    let mut sim = Sim::new(vec![
        unit("m.control", Service),
        unit("m.controllers", Oneshot)
            .requires(&["m.control"])
            .after(&["m.control"]),
        unit("m.stack", Target).requires(&["m.control"]),
        unit("m.bridge", Service).requires(&["m.stack"]),
    ]);
    start_all(
        &mut sim,
        &["m.control", "m.controllers", "m.stack", "m.bridge"],
    );
    sim.finish_oneshot("m.controllers", 0);
    sim.started.clear();

    sim.set_state("m.control", State::AutoRestart);
    sim.settle();
    assert!(sim.started.is_empty());

    sim.send("m.control", Event::RestartTimer);
    sim.settle();
    assert_eq!(sim.started, ["m.controllers"]);
    sim.finish_oneshot("m.controllers", 0);
    assert_eq!(*sim.state("m.controllers"), State::Active);
    assert!(!sim.stopped.contains(&"m.bridge".to_string()));
    assert!(sim.scheduler.is_idle());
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

/// Every module.toml of the repository, read from a copy of the catalog that has no
/// `.lucy/installed.json`, so the local module choice never filters it.
fn repository_registry() -> (Registry, TempDir) {
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../..");
    let copy = tempfile::tempdir().unwrap();
    let catalog = catalog_file(&repo);
    let catalog_copy = catalog_file(copy.path());
    fs::create_dir_all(catalog_copy.parent().unwrap()).unwrap();
    fs::copy(&catalog, &catalog_copy).unwrap();
    let parsed: serde_json::Value =
        serde_json::from_str(&fs::read_to_string(&catalog).unwrap()).unwrap();
    for module in parsed["modules"].as_array().unwrap() {
        if let Some(path) = module["path"].as_str() {
            let dir = copy.path().join(path);
            fs::create_dir_all(&dir).unwrap();
            fs::copy(repo.join(path).join("module.toml"), dir.join("module.toml")).unwrap();
        }
    }
    (Registry::load(copy.path()).unwrap(), copy)
}

/// `root` and everything it requires or wants, from the real manifests, all active.
/// Keep the returned directory alive: the unit paths point into it.
fn real_instance(root: &str, arg: &str) -> (Sim, TempDir) {
    let (mut registry, dir) = repository_registry();
    let root = UnitName::parse(root).unwrap();
    registry.set_instance_args(root.instance.as_deref().unwrap(), Some(vec![arg.into()]));
    let mut defs = BTreeMap::new();
    let mut queue = vec![root];
    while let Some(name) = queue.pop() {
        if defs.contains_key(&name.to_string()) {
            continue;
        }
        // Any port: the graph is what matters, not where units listen.
        registry.set_instance_port(&name.to_string(), Some(40000));
        let def = registry.instantiate(&name).unwrap();
        queue.extend(def.requires.iter().chain(&def.wants).cloned());
        defs.insert(name.to_string(), def);
    }
    let states = defs.keys().map(|n| (n.clone(), State::Active)).collect();
    let sim = Sim {
        defs,
        states,
        scheduler: Default::default(),
        started: vec![],
        stopped: vec![],
    };
    (sim, dir)
}

const INFRA: [&str; 3] = ["core.zenohd@arm", "core.api@arm", "core.config@arm"];

fn assert_restart(sim: &Sim, root: &str, kept: &[&str], restarted: &[&str]) {
    let set = restart_set(root, &sim.world());
    for unit in kept {
        assert!(!set.contains(*unit), "{unit} restarted: {set:?}");
    }
    for unit in restarted {
        assert!(set.contains(*unit), "{unit} not restarted: {set:?}");
    }
}

#[test]
fn the_api_starts_once_the_robot_config_answers() {
    let (sim, _dir) = real_instance("lucy.emulator@arm", "so_arm101_urdf");
    let config = UnitName::parse("core.config@arm").unwrap();
    assert!(sim.defs["core.api@arm"].after.contains(&config));
    assert!(sim.defs["core.config@arm"].ready.is_some());
}

const HARDWARE_STACK: [&str; 11] = [
    "hardware.stack@arm",
    "hardware.usb_access@arm",
    "hardware.urdf@arm",
    "core.rsp@arm",
    "hardware.calibrated@arm",
    "hardware.control@arm",
    "hardware.controllers@arm",
    "hardware.torque@arm",
    "hardware.robot@arm",
    "so_arm101_urdf.robot@arm",
    "lucy.hardware@arm",
];

#[test]
fn restarting_the_hardware_stack_keeps_the_infra_up() {
    let (sim, _dir) = real_instance("lucy.hardware@arm", "so_arm101_urdf");
    let mut kept = INFRA.to_vec();
    kept.push("hardware.calibration@arm");
    assert_restart(&sim, "hardware.stack@arm", &kept, &HARDWARE_STACK);
}

/// Guards `hardware.torque@` being only ordered after `core.config@`: with a dependency,
/// config@ is a stack member that only the running wizard keeps out, and this test fails.
#[test]
fn restarting_the_hardware_stack_keeps_the_infra_up_without_the_wizard() {
    let (mut sim, _dir) = real_instance("lucy.hardware@arm", "so_arm101_urdf");
    sim.set_state(
        "hardware.calibration@arm",
        State::Failed {
            reason: "crashed".into(),
        },
    );
    assert_restart(&sim, "hardware.stack@arm", &INFRA, &HARDWARE_STACK);
}

/// An arm that is not calibrated yet: the gate failed and took ros2_control down with
/// it, while `hardware.stack@` stayed up (it only wants them).
fn uncalibrated(sim: &mut Sim) {
    for unit in [
        "hardware.calibrated@arm",
        "hardware.control@arm",
        "hardware.controllers@arm",
    ] {
        sim.set_state(
            unit,
            State::Failed {
                reason: "not calibrated".into(),
            },
        );
    }
}

/// Restarts `hardware.stack@arm` and plays it out: the replayed calibration gate exits
/// with `gate`, every other oneshot succeeds and every service gets ready.
fn restart_the_hardware_stack(sim: &mut Sim, gate: i32) {
    for unit in restart_set("hardware.stack@arm", &sim.world()) {
        sim.scheduler.restart(&unit);
    }
    sim.settle();
    finish_the_hardware_start(sim, gate);
}

fn finish_the_hardware_start(sim: &mut Sim, gate: i32) {
    loop {
        let pending: Vec<String> = sim
            .states
            .iter()
            .filter(|(_, state)| **state == State::Activating)
            .map(|(name, _)| name.clone())
            .collect();
        if pending.is_empty() {
            break;
        }
        for unit in pending {
            let code = if unit == "hardware.calibrated@arm" {
                gate
            } else {
                0
            };
            match sim.defs[&unit].kind {
                Oneshot => sim.send(&unit, Event::Exited(Exit::Code(code))),
                _ => sim.send(&unit, Event::Ready),
            }
        }
        sim.settle();
    }
}

fn kept_with_the_wizard() -> Vec<&'static str> {
    let mut kept = INFRA.to_vec();
    kept.push("hardware.calibration@arm");
    kept
}

#[test]
fn restarting_the_uncalibrated_hardware_stack_retries_ros2_control() {
    let (mut sim, _dir) = real_instance("lucy.hardware@arm", "so_arm101_urdf");
    uncalibrated(&mut sim);
    let kept = kept_with_the_wizard();
    assert_restart(&sim, "hardware.stack@arm", &kept, &HARDWARE_STACK);

    // The calibration was applied: the replayed gate passes, ros2_control comes back.
    restart_the_hardware_stack(&mut sim, 0);
    for unit in ["hardware.control@arm", "hardware.controllers@arm"] {
        assert_eq!(*sim.state(unit), State::Active, "{unit}");
    }
    for unit in kept {
        assert!(!sim.started.iter().any(|s| s == unit), "{unit} restarted");
    }
}

/// Still not calibrated: the replayed gate fails again, so ros2_control is never
/// spawned and stays failed with the controllers, while the stack stays up.
#[test]
fn restarting_the_still_uncalibrated_hardware_stack_leaves_ros2_control_failed() {
    let (mut sim, _dir) = real_instance("lucy.hardware@arm", "so_arm101_urdf");
    uncalibrated(&mut sim);
    restart_the_hardware_stack(&mut sim, 1);
    assert!(sim.started.iter().any(|s| s == "hardware.calibrated@arm"));
    assert!(!sim.started.iter().any(|s| s == "hardware.control@arm"));
    for unit in ["hardware.control@arm", "hardware.controllers@arm"] {
        assert!(
            matches!(sim.state(unit), State::Failed { .. }),
            "{unit}: {:?}",
            sim.state(unit)
        );
    }
    assert_eq!(*sim.state("hardware.stack@arm"), State::Active);
    for unit in kept_with_the_wizard() {
        assert!(!sim.started.iter().any(|s| s == unit), "{unit} restarted");
    }
}

#[test]
fn restarting_the_hardware_stack_restarts_the_bridges_after_the_urdf() {
    for robot in ["so_arm101_urdf", "inmoov_urdf", "inmoov_i2_urdf"] {
        let (mut sim, _dir) = real_instance("lucy.hardware@arm", robot);
        let bridges: Vec<String> = sim
            .defs
            .keys()
            .filter(|name| name.starts_with(&format!("{robot}.bridge_")))
            .cloned()
            .collect();
        assert!(!bridges.is_empty(), "{robot}");
        for unit in restart_set("hardware.stack@arm", &sim.world()) {
            sim.scheduler.restart(&unit);
        }
        sim.settle();
        sim.send("hardware.usb_access@arm", Event::Exited(Exit::Code(0)));
        sim.settle();
        assert_eq!(*sim.state("hardware.urdf@arm"), State::Activating);
        for bridge in &bridges {
            assert!(sim.stopped.contains(bridge), "{bridge} kept running");
            assert!(!sim.started.contains(bridge), "{bridge} before the urdf");
        }
        finish_the_hardware_start(&mut sim, 0);
        for bridge in &bridges {
            assert!(sim.started.contains(bridge), "{bridge} not started");
            assert_eq!(*sim.state(bridge), State::Active, "{bridge}");
        }
    }
}

#[test]
fn restarting_the_emulator_stack_keeps_the_infra_up() {
    let (sim, _dir) = real_instance("lucy.emulator@arm", "so_arm101_urdf");
    let restarted = [
        "emulator.stack@arm",
        "emulator.urdf@arm",
        "core.rsp@arm",
        "emulator.control@arm",
        "emulator.controllers@arm",
        "emulator.robot@arm",
        "lucy.emulator@arm",
    ];
    assert_restart(&sim, "emulator.stack@arm", &INFRA, &restarted);
}
