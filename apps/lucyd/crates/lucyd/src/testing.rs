use std::collections::BTreeMap;
use std::path::PathBuf;
use std::time::Duration;

use lucyd_proto::UnitKind;

use crate::fsm::{transition, Action, Event, Exit, Profile, State};
use crate::name::UnitName;
use crate::scheduler::{Scheduler, Status, World};
use crate::spec::RestartPolicy;
use crate::unit::UnitDef;

pub struct UnitBuilder(UnitDef);

pub fn unit(name: &str, kind: UnitKind) -> UnitBuilder {
    UnitBuilder(UnitDef {
        name: UnitName::parse(name).unwrap(),
        kind,
        description: None,
        exec: if kind == UnitKind::Target {
            vec![]
        } else {
            vec!["x".into()]
        },
        env: BTreeMap::new(),
        cwd: PathBuf::new(),
        requires: vec![],
        wants: vec![],
        after: vec![],
        before: vec![],
        optional: Default::default(),
        restart: RestartPolicy::No,
        restart_sec: Duration::ZERO,
        relaunch: true,
        stop_timeout: Duration::ZERO,
        ready: None,
        timer: None,
        resources: Default::default(),
    })
}

fn names(items: &[&str]) -> Vec<UnitName> {
    items.iter().map(|n| UnitName::parse(n).unwrap()).collect()
}

impl UnitBuilder {
    pub fn requires(mut self, items: &[&str]) -> Self {
        self.0.requires = names(items);
        if self.0.kind == UnitKind::Target {
            self.0.after.extend(names(items));
        }
        self
    }

    pub fn wants(mut self, items: &[&str]) -> Self {
        self.0.wants = names(items);
        if self.0.kind == UnitKind::Target {
            self.0.after.extend(names(items));
        }
        self
    }

    pub fn after(mut self, items: &[&str]) -> Self {
        self.0.after.extend(names(items));
        self
    }

    pub fn before(mut self, items: &[&str]) -> Self {
        self.0.before = names(items);
        self
    }

    pub fn build(self) -> UnitDef {
        self.0
    }
}

pub struct Sim {
    pub defs: BTreeMap<String, UnitDef>,
    pub states: BTreeMap<String, State>,
    pub scheduler: Scheduler,
    pub started: Vec<String>,
    pub stopped: Vec<String>,
}

impl Sim {
    pub fn new(units: Vec<UnitBuilder>) -> Sim {
        let defs: BTreeMap<String, UnitDef> = units
            .into_iter()
            .map(|b| (b.0.name.to_string(), b.0))
            .collect();
        let states = defs.keys().map(|n| (n.clone(), State::Inactive)).collect();
        Sim {
            defs,
            states,
            scheduler: Scheduler::default(),
            started: vec![],
            stopped: vec![],
        }
    }

    pub fn world(&self) -> World<'_> {
        world_of(&self.defs, &self.states)
    }

    pub fn state(&self, unit: &str) -> &State {
        &self.states[unit]
    }

    pub fn set_state(&mut self, unit: &str, state: State) {
        self.states.insert(unit.to_string(), state);
    }

    pub fn send(&mut self, unit: &str, event: Event) {
        let def = &self.defs[unit];
        let profile = Profile {
            kind: def.kind,
            has_ready_probe: def.ready.is_some(),
            restart: def.restart,
        };
        let (state, actions) = transition(&self.states[unit], &profile, event);
        self.states.insert(unit.to_string(), state);
        for action in actions {
            match action {
                Action::Spawn => self.send(unit, Event::Spawned),
                Action::Terminate => self.send(unit, Event::Exited(Exit::Signal)),
                _ => {}
            }
        }
    }

    pub fn settle(&mut self) {
        for _ in 0..100 {
            let sends = self.scheduler.step(&world_of(&self.defs, &self.states));
            if sends.is_empty() {
                return;
            }
            for (unit, event) in sends {
                match event {
                    Event::Start => self.started.push(unit.clone()),
                    Event::Stop { .. } if !self.states[&unit].is_down() => {
                        self.stopped.push(unit.clone())
                    }
                    _ => {}
                }
                self.send(&unit, event);
            }
        }
        panic!("the scheduler never settled");
    }

    pub fn finish_oneshot(&mut self, unit: &str, code: i32) {
        self.send(unit, Event::Exited(Exit::Code(code)));
        self.settle();
    }
}

fn world_of<'a>(
    defs: &'a BTreeMap<String, UnitDef>,
    states: &'a BTreeMap<String, State>,
) -> World<'a> {
    defs.iter()
        .map(|(name, def)| {
            (
                name.clone(),
                Status {
                    def,
                    state: &states[name],
                },
            )
        })
        .collect()
}
