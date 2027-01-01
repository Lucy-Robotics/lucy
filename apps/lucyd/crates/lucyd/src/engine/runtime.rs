use std::collections::BTreeMap;
use std::sync::Arc;
use std::time::{Duration, SystemTime};

use lucyd_proto::{ActiveState, JobKind};
use tokio::task::AbortHandle;
use tokio::time::Instant;

use super::commands::ZENOH_CLIENT;
use super::{Engine, Input};
use crate::fsm::{transition, Action, Event, Exit, Profile, State};
use crate::logs::UnitLog;
use crate::probe;
use crate::process::{self, Supervised};
use crate::ros_logs;
use crate::scheduler::{Status, World};
use crate::unit::UnitDef;

pub struct UnitRuntime {
    pub def: UnitDef,
    pub state: State,
    pub generation: u64,
    pub process: Option<Supervised>,
    ready_probe: Option<AbortHandle>,
    /// Kept across automatic restarts, so a service that crashes at each start ends up failed.
    ready_deadline: Option<Instant>,
    pub since: SystemTime,
    pub exit_code: Option<i32>,
    pub log: Arc<UnitLog>,
    pub next_fire: Option<SystemTime>,
    pub published: Option<(ActiveState, Option<JobKind>, Option<String>)>,
}

impl UnitRuntime {
    pub fn new(def: UnitDef) -> UnitRuntime {
        UnitRuntime {
            def,
            state: State::Inactive,
            generation: 0,
            process: None,
            ready_probe: None,
            ready_deadline: None,
            since: SystemTime::now(),
            exit_code: None,
            log: Arc::default(),
            next_fire: None,
            published: None,
        }
    }

    fn profile(&self) -> Profile {
        Profile {
            kind: self.def.kind,
            has_ready_probe: self.def.ready.is_some(),
            restart: self.def.restart,
        }
    }
}

pub fn world(units: &BTreeMap<String, UnitRuntime>) -> World<'_> {
    units
        .iter()
        .map(|(name, unit)| {
            (
                name.clone(),
                Status {
                    def: &unit.def,
                    state: &unit.state,
                },
            )
        })
        .collect()
}

impl Engine {
    pub(super) fn deliver(&mut self, name: &str, event: Event) {
        let Some(unit) = self.units.get_mut(name) else {
            return;
        };
        if matches!(event, Event::Start | Event::Ready) {
            unit.ready_deadline = None;
        }
        let (state, actions) = transition(&unit.state, &unit.profile(), event);
        let changed = state.public() != unit.state.public();
        if changed {
            unit.since = SystemTime::now();
        }
        unit.state = state;
        if unit.state != State::Activating {
            if let Some(probe) = unit.ready_probe.take() {
                probe.abort();
            }
        }
        if changed {
            self.publish(name);
            self.notify_timers(name);
        }
        for action in actions {
            self.perform(name, action);
        }
    }

    pub(super) fn on_exit(&mut self, name: &str, generation: u64, exit: Exit) {
        let Some(unit) = self.units.get_mut(name) else {
            return;
        };
        if unit.generation != generation {
            return;
        }
        unit.process = None;
        unit.exit_code = match exit {
            Exit::Code(code) => Some(code),
            Exit::Signal => None,
        };
        unit.log.push(format!("lucyd: {}", exit.describe()));
        self.deliver(name, Event::Exited(exit));
    }

    /// Instanced units learn their instance (`LUCY_INSTANCE`, `LUCY_ARG1`, ...) and, when it runs a
    /// zenoh router, talk to it unless their own `env` says otherwise.
    fn with_instance_env(&self, mut def: UnitDef) -> UnitDef {
        let Some(instance) = def.name.instance.clone() else {
            return def;
        };
        let args = match self.registry.instance_args(&instance) {
            Some(args) if !args.is_empty() => args,
            _ => std::slice::from_ref(&instance),
        };
        for (index, arg) in args.iter().enumerate() {
            def.env
                .insert(format!("LUCY_ARG{}", index + 1), arg.clone());
        }
        if self.zenoh_router_port(&instance).is_some() {
            let config = self.registry.runtime.join(&instance).join(ZENOH_CLIENT);
            for (key, value) in [
                ("RMW_IMPLEMENTATION", "rmw_zenoh_cpp".to_string()),
                ("ZENOH_SESSION_CONFIG_URI", config.display().to_string()),
            ] {
                def.env.entry(key.into()).or_insert(value);
            }
        }
        def.env.insert("LUCY_INSTANCE".into(), instance);
        def
    }

    fn with_reloaded_env(&self, mut def: UnitDef) -> UnitDef {
        for (key, value) in &self.environment {
            def.env.entry(key.clone()).or_insert_with(|| value.clone());
        }
        def
    }

    /// What a unit runs with. A `ROS_LOG_DIR` that the user chose stays.
    fn with_run_env(&self, def: UnitDef) -> UnitDef {
        let mut def = self.with_reloaded_env(self.with_instance_env(def));
        if std::env::var_os(ros_logs::VARIABLE).is_none() {
            let folder = ros_logs::folder(&self.registry.runtime);
            def.env
                .entry(ros_logs::VARIABLE.into())
                .or_insert_with(|| folder.display().to_string());
        }
        def
    }

    fn perform(&mut self, name: &str, action: Action) {
        if matches!(
            action,
            Action::ArmInitial
                | Action::ArmAfterActive
                | Action::ArmAfterInactive
                | Action::Disarm
                | Action::Fire
        ) {
            return self.perform_timer(name, action);
        }
        let log_dir = self.registry.runtime.join("logs");
        let inputs = self.inputs.clone();
        let Some(unit) = self.units.get_mut(name) else {
            return;
        };
        let generation = unit.generation;
        match action {
            Action::Spawn => {
                unit.generation += 1;
                let generation = unit.generation;
                unit.exit_code = None;
                unit.log.open_file(&log_dir.join(format!("{name}.log")));
                unit.log
                    .push(format!("lucyd: starting {}", unit.def.exec.join(" ")));
                let unit_name = name.to_string();
                let (def, log) = (unit.def.clone(), unit.log.clone());
                let def = self.with_run_env(def);
                let spawned = process::spawn(&def, log, move |exit| {
                    let _ = inputs.send(Input::Exited {
                        unit: unit_name,
                        generation,
                        exit,
                    });
                });
                let Some(unit) = self.units.get_mut(name) else {
                    return;
                };
                let event = match spawned {
                    Ok(process) => {
                        unit.process = Some(process);
                        Event::Spawned
                    }
                    Err(error) => {
                        Event::SpawnFailed(format!("cannot run `{}`: {error}", unit.def.exec[0]))
                    }
                };
                self.deliver(name, event);
            }
            Action::StartReadyProbe => {
                let def = unit.def.clone();
                let Some(readiness) = &def.ready else {
                    return;
                };
                let deadline = *unit
                    .ready_deadline
                    .get_or_insert_with(|| Instant::now() + readiness.timeout);
                let def = self.with_run_env(def);
                let unit_name = name.to_string();
                let probe = tokio::spawn(async move {
                    let event = match probe::wait_ready(&def, deadline).await {
                        true => Event::Ready,
                        false => Event::ReadyTimeout,
                    };
                    let _ = inputs.send(Input::Timer {
                        unit: unit_name,
                        generation,
                        event,
                    });
                });
                if let Some(unit) = self.units.get_mut(name) {
                    unit.ready_probe = Some(probe.abort_handle());
                }
            }
            Action::Terminate => {
                if let Some(process) = &unit.process {
                    process.terminate();
                }
            }
            Action::Kill => {
                if let Some(process) = &unit.process {
                    process.kill();
                }
            }
            Action::ArmStopTimer => arm(
                inputs,
                name,
                generation,
                unit.def.stop_timeout,
                Event::StopTimeout,
            ),
            Action::ArmRestartTimer => {
                let restart_sec = unit.def.restart_sec;
                let ready_left = unit
                    .ready_deadline
                    .map(|deadline| deadline.saturating_duration_since(Instant::now()));
                let (delay, event) = match ready_left {
                    Some(left) if left <= restart_sec => (left, Event::ReadyTimeout),
                    _ => (restart_sec, Event::RestartTimer),
                };
                arm(inputs, name, generation, delay, event);
            }
            Action::ArmInitial
            | Action::ArmAfterActive
            | Action::ArmAfterInactive
            | Action::Disarm
            | Action::Fire => unreachable!("timer actions are handled above"),
        }
    }
}

pub(super) fn arm(
    inputs: tokio::sync::mpsc::UnboundedSender<Input>,
    name: &str,
    generation: u64,
    delay: Duration,
    event: Event,
) {
    let unit = name.to_string();
    tokio::spawn(async move {
        tokio::time::sleep(delay).await;
        let _ = inputs.send(Input::Timer {
            unit,
            generation,
            event,
        });
    });
}
