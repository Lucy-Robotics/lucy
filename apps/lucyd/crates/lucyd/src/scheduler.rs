use std::collections::{BTreeMap, BTreeSet};

use lucyd_proto::JobKind;

use crate::fsm::{Event, State};
use crate::graph::predecessors;
use crate::plan::running_processes_requiring;
use crate::unit::UnitDef;

pub struct Status<'a> {
    pub def: &'a UnitDef,
    pub state: &'a State,
}

pub type World<'a> = BTreeMap<String, Status<'a>>;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Job {
    pub kind: JobKind,
    pub failure: Option<String>,
    pub dispatched: bool,
}

#[derive(Default, Debug)]
pub struct Scheduler {
    jobs: BTreeMap<String, Job>,
}

enum Decision {
    Wait,
    Done,
    Send(Event),
    SendAndDone(Event),
    BecomeStart,
}

impl Scheduler {
    pub fn job(&self, unit: &str) -> Option<&Job> {
        self.jobs.get(unit)
    }

    pub fn is_idle(&self) -> bool {
        self.jobs.is_empty()
    }

    pub fn start(&mut self, unit: &str) {
        let keep = self
            .jobs
            .get(unit)
            .is_some_and(|job| matches!(job.kind, JobKind::Start | JobKind::Restart));
        if !keep {
            self.set(unit, JobKind::Start, None);
        }
    }

    pub fn stop(&mut self, unit: &str, failure: Option<String>) {
        self.set(unit, JobKind::Stop, failure);
    }

    pub fn restart(&mut self, unit: &str) {
        self.set(unit, JobKind::Restart, None);
    }

    pub fn step(&mut self, world: &World) -> Vec<(String, Event)> {
        self.stop_dependents_of_lost_units(world);
        self.restart_dependents_of_crashed_units(world);
        let before = predecessors(world.values().map(|status| status.def));
        let mut sends = Vec::new();
        loop {
            let jobs_before = self.jobs.clone();
            self.pass(world, &before, &mut sends);
            if !sends.is_empty() || self.jobs == jobs_before {
                return sends;
            }
        }
    }

    fn pass(
        &mut self,
        world: &World,
        before: &BTreeMap<String, BTreeSet<String>>,
        sends: &mut Vec<(String, Event)>,
    ) {
        let names: Vec<String> = self.jobs.keys().cloned().collect();
        for name in names {
            let Some(status) = world.get(&name) else {
                self.jobs.remove(&name);
                continue;
            };
            loop {
                let job = self.jobs[&name].clone();
                match self.decide(&name, &job, status, world, before) {
                    Decision::Wait => {}
                    Decision::Done => {
                        self.jobs.remove(&name);
                    }
                    Decision::Send(event) => {
                        self.jobs.get_mut(&name).unwrap().dispatched = true;
                        sends.push((name.clone(), event));
                    }
                    Decision::SendAndDone(event) => {
                        self.jobs.remove(&name);
                        sends.push((name.clone(), event));
                    }
                    Decision::BecomeStart => {
                        self.set(&name, JobKind::Start, None);
                        continue;
                    }
                }
                break;
            }
        }
    }

    fn set(&mut self, unit: &str, kind: JobKind, failure: Option<String>) {
        self.jobs.insert(
            unit.to_string(),
            Job {
                kind,
                failure,
                dispatched: false,
            },
        );
    }

    fn decide(
        &self,
        name: &str,
        job: &Job,
        status: &Status,
        world: &World,
        before: &BTreeMap<String, BTreeSet<String>>,
    ) -> Decision {
        let state = status.state;
        match (job.kind, job.dispatched) {
            (JobKind::Start, true) => match state {
                State::Activating | State::Deactivating { .. } => Decision::Wait,
                _ => Decision::Done,
            },
            (JobKind::Start, false) => match state {
                State::Active => Decision::Done,
                State::Activating | State::Deactivating { .. } => Decision::Wait,
                State::Inactive | State::Failed { .. } | State::AutoRestart => {
                    self.decide_start(name, status, world, before)
                }
            },
            (JobKind::Stop, true) => match state.is_down() {
                true => Decision::Done,
                false => Decision::Wait,
            },
            (JobKind::Restart, true) => match state.is_down() {
                true => Decision::BecomeStart,
                false => Decision::Wait,
            },
            (JobKind::Stop | JobKind::Restart, false) => match state {
                State::Inactive => Decision::done_or_start(job.kind),
                State::Failed { .. } if job.kind == JobKind::Restart => Decision::BecomeStart,
                State::Failed { .. } if job.failure.is_none() => {
                    Decision::SendAndDone(Event::Stop { failure: None })
                }
                State::Failed { .. } => Decision::Done,
                State::AutoRestart if job.kind == JobKind::Restart => Decision::BecomeStart,
                State::AutoRestart => Decision::SendAndDone(Event::Stop {
                    failure: job.failure.clone(),
                }),
                State::Deactivating { .. } => Decision::Wait,
                State::Activating | State::Active => self.decide_stop(name, job, world, before),
            },
        }
    }

    fn decide_start(
        &self,
        name: &str,
        status: &Status,
        world: &World,
        before: &BTreeMap<String, BTreeSet<String>>,
    ) -> Decision {
        let ordering_pending = before.get(name).into_iter().flatten().any(|earlier| {
            earlier != name
                && (self.jobs.contains_key(earlier)
                    || world.get(earlier).is_some_and(|s| {
                        matches!(s.state, State::Activating | State::Deactivating { .. })
                    }))
        });
        if ordering_pending {
            return Decision::Wait;
        }
        for required in &status.def.requires {
            let required = required.to_string();
            if let Some(dependency) = world.get(&required) {
                if *dependency.state == State::AutoRestart {
                    return Decision::Wait;
                }
                if dependency.state.is_down() && !self.jobs.contains_key(&required) {
                    return Decision::SendAndDone(Event::DependencyFailed(lost_reason(
                        &required,
                        dependency.state,
                    )));
                }
            }
        }
        Decision::Send(Event::Start)
    }

    fn decide_stop(
        &self,
        name: &str,
        job: &Job,
        world: &World,
        before: &BTreeMap<String, BTreeSet<String>>,
    ) -> Decision {
        let later_still_up = before.iter().any(|(later, earlier)| {
            later != name
                && earlier.contains(name)
                && self
                    .jobs
                    .get(later)
                    .is_some_and(|j| matches!(j.kind, JobKind::Stop | JobKind::Restart))
                && world.get(later).is_some_and(|s| !s.state.is_down())
        });
        if later_still_up {
            Decision::Wait
        } else {
            Decision::Send(Event::Stop {
                failure: job.failure.clone(),
            })
        }
    }

    fn is_busy(&self, unit: &str) -> bool {
        self.jobs
            .get(unit)
            .is_some_and(|job| !(job.kind == JobKind::Start && job.dispatched))
    }

    fn restart_dependents_of_crashed_units(&mut self, world: &World) {
        for (name, status) in world {
            if *status.state != State::AutoRestart || self.jobs.contains_key(name) {
                continue;
            }
            for dependent in running_processes_requiring(name, world) {
                if !self.is_busy(&dependent) {
                    self.restart(&dependent);
                }
            }
        }
    }

    fn stop_dependents_of_lost_units(&mut self, world: &World) {
        for (name, status) in world {
            if !matches!(status.state, State::Activating | State::Active) {
                continue;
            }
            if self.is_busy(name) {
                continue;
            }
            let lost = status.def.requires.iter().find_map(|required| {
                let required = required.to_string();
                let dependency = world.get(&required)?;
                (dependency.state.is_down() && !self.jobs.contains_key(&required))
                    .then(|| lost_reason(&required, dependency.state))
            });
            if let Some(reason) = lost {
                self.stop(name, Some(reason));
            }
        }
    }
}

impl Decision {
    fn done_or_start(kind: JobKind) -> Decision {
        if kind == JobKind::Restart {
            Decision::BecomeStart
        } else {
            Decision::Done
        }
    }
}

fn lost_reason(dependency: &str, state: &State) -> String {
    match state {
        State::Failed { .. } => format!("dependency {dependency} failed"),
        _ => format!("dependency {dependency} is not active"),
    }
}

#[cfg(test)]
#[path = "scheduler_tests.rs"]
mod tests;
