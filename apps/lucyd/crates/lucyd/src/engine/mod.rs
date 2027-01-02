mod commands;
mod exclusive_claims;
mod reload;
mod report;
mod runtime;
mod snapshot;
mod timers;
#[cfg(windows)]
mod windows_session;

use std::collections::BTreeMap;
use std::time::Duration;

use lucyd_proto::{Command, DaemonPhase, Event, JobKind, Reply, PROTO_VERSION};
use tokio::sync::{broadcast, mpsc, oneshot};
use tokio::task::JoinHandle;

use crate::environment::Environment;
use crate::fsm::{self, Exit};
use crate::registry::Registry;
use crate::scheduler::Scheduler;
use runtime::UnitRuntime;

const SHUTDOWN_GRACE: Duration = Duration::from_secs(5);
const EVENT_BACKLOG: usize = 1024;

type Answer = Result<Reply, String>;

pub struct ReplySender(Option<Box<dyn FnOnce(Answer) + Send>>);

impl ReplySender {
    fn send(mut self, answer: Answer) {
        if let Some(reply) = self.0.take() {
            reply(answer);
        }
    }
}

impl Drop for ReplySender {
    fn drop(&mut self) {
        if let Some(reply) = self.0.take() {
            reply(Err("lucyd is shutting down".to_string()));
        }
    }
}

/// Runtime state of one instance: arguments (`%1`, `%2`, ...), allocated resources. Released
/// when every unit `@<instance>` is down.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct InstanceEntry {
    pub args: Vec<String>,
    /// unit key (`module.unit@instance`) → allocated tcp port (`%p` of that unit).
    pub port_of: BTreeMap<String, u16>,
    pub exclusive: Vec<String>,
    pub no_relaunch: bool,
}

impl InstanceEntry {
    pub fn ports(&self) -> Vec<u16> {
        self.port_of.values().copied().collect()
    }
}

pub enum Input {
    Request {
        command: Command,
        reply: ReplySender,
    },
    Exited {
        unit: String,
        generation: u64,
        exit: Exit,
    },
    Timer {
        unit: String,
        generation: u64,
        event: fsm::Event,
    },
    Reload {
        environment: Result<Environment, String>,
        reply: ReplySender,
    },
    ShutdownDeadline,
}

#[derive(Clone)]
pub struct EngineHandle {
    inputs: mpsc::UnboundedSender<Input>,
    events: broadcast::Sender<Event>,
}

impl EngineHandle {
    pub fn submit(&self, command: Command, reply: impl FnOnce(Answer) + Send + 'static) {
        let reply = ReplySender(Some(Box::new(reply)));
        let _ = self.inputs.send(Input::Request { command, reply });
    }

    pub async fn request(&self, command: Command) -> Answer {
        let (reply, answer) = oneshot::channel();
        self.submit(command, |result| {
            let _ = reply.send(result);
        });
        answer.await.expect("a dropped ReplySender answers")
    }

    pub fn subscribe(&self) -> broadcast::Receiver<Event> {
        self.events.subscribe()
    }
}

pub struct Engine {
    registry: Registry,
    environment: Environment,
    units: BTreeMap<String, UnitRuntime>,
    invalid: BTreeMap<String, String>,
    /// Instance name → runtime entry. Mirrored into `the registry` so
    /// rebuilds from a bare name keep the arguments and the allocated port.
    instances: BTreeMap<String, InstanceEntry>,
    scheduler: Scheduler,
    phase: DaemonPhase,
    inputs: mpsc::UnboundedSender<Input>,
    events: broadcast::Sender<Event>,
    /// State changes held until the snapshot has them: a crash relaunches what was announced.
    unsent: Vec<Event>,
    shutdown_waiters: Vec<ReplySender>,
    snapshot_failing: bool,
}

pub fn spawn(registry: Registry) -> anyhow::Result<(EngineHandle, JoinHandle<()>)> {
    let (inputs, receiver) = mpsc::unbounded_channel();
    let (events, _) = broadcast::channel(EVENT_BACKLOG);
    let mut engine = Engine {
        registry,
        environment: Environment::new(),
        units: BTreeMap::new(),
        invalid: BTreeMap::new(),
        instances: BTreeMap::new(),
        scheduler: Scheduler::default(),
        phase: DaemonPhase::Loading,
        inputs: inputs.clone(),
        events: events.clone(),
        unsent: Vec::new(),
        shutdown_waiters: Vec::new(),
        snapshot_failing: false,
    };
    engine.load_plain_units();
    engine.restore_snapshot()?;
    engine.phase = DaemonPhase::Running;
    let task = tokio::spawn(engine.run(receiver));
    Ok((EngineHandle { inputs, events }, task))
}

impl Engine {
    async fn run(mut self, mut receiver: mpsc::UnboundedReceiver<Input>) {
        self.tick();
        while let Some(input) = receiver.recv().await {
            self.handle(input);
            self.tick();
            if self.finished_shutdown() {
                snapshot::clear(&self.registry.runtime);
                for waiter in self.shutdown_waiters.drain(..) {
                    waiter.send(Ok(Reply::Done));
                }
                return;
            }
        }
    }

    fn tick(&mut self) {
        self.settle();
        self.release_instances();
        self.publish_changes();
        self.write_snapshot();
        for event in self.unsent.drain(..) {
            let _ = self.events.send(event);
        }
    }

    fn handle(&mut self, input: Input) {
        match input {
            Input::Request { command, reply } => self.answer(command, reply),
            Input::Exited {
                unit,
                generation,
                exit,
            } => self.on_exit(&unit, generation, exit),
            Input::Timer {
                unit,
                generation,
                event,
            } => {
                if self
                    .units
                    .get(&unit)
                    .is_some_and(|u| u.generation == generation)
                {
                    self.deliver(&unit, event);
                }
            }
            Input::Reload { environment, reply } => {
                reply.send(self.reload(environment).map(|_| Reply::Done));
            }
            Input::ShutdownDeadline => {
                let up: Vec<String> = self
                    .units
                    .iter()
                    .filter(|(_, unit)| !unit.state.is_down())
                    .map(|(name, _)| name.clone())
                    .collect();
                tracing::warn!("shutdown deadline reached, still up: {}", up.join(", "));
                for name in up {
                    self.deliver(&name, fsm::Event::Stop { failure: None });
                }
                for unit in self.units.values() {
                    if let Some(process) = &unit.process {
                        process.kill();
                    }
                }
            }
        }
    }

    fn answer(&mut self, command: Command, reply: ReplySender) {
        let result = match command {
            Command::Hello { .. } => Ok(Reply::Hello {
                daemon_version: env!("CARGO_PKG_VERSION").to_string(),
                proto: PROTO_VERSION,
                workspace: self.registry.workspace.to_string_lossy().into_owned(),
                phase: self.phase,
            }),
            Command::List => Ok(Reply::Modules {
                modules: self.modules_report(),
            }),
            Command::Get { unit } => self.detail_report(&unit).map(|unit| Reply::Unit {
                unit: Box::new(unit),
            }),
            Command::Tree { unit } => self.tree_report(&unit).map(|root| Reply::Tree { root }),
            Command::Start { unit, args } => {
                self.start(&unit, args).map(|unit| Reply::Started { unit })
            }
            Command::Stop { unit } => self.stop(&unit).map(|_| Reply::Done),
            Command::Restart { unit } => self.restart(&unit).map(|_| Reply::Done),
            Command::Reload => return self.begin_reload(reply),
            Command::Subscribe => Ok(Reply::Done),
            Command::Instances => Ok(Reply::Instances {
                instances: self.instances_report(),
            }),
            Command::Shutdown => {
                self.begin_shutdown();
                self.shutdown_waiters.push(reply);
                return;
            }
        };
        reply.send(result);
    }

    fn begin_shutdown(&mut self) {
        if self.phase == DaemonPhase::ShuttingDown {
            return;
        }
        self.phase = DaemonPhase::ShuttingDown;
        let _ = self.events.send(Event::ShuttingDown);
        let names: Vec<String> = self.units.keys().cloned().collect();
        for name in names {
            self.scheduler.stop(&name, None);
        }
        let longest = self
            .units
            .values()
            .map(|unit| unit.def.stop_timeout)
            .max()
            .unwrap_or_default();
        let inputs = self.inputs.clone();
        tokio::spawn(async move {
            tokio::time::sleep(longest + SHUTDOWN_GRACE).await;
            let _ = inputs.send(Input::ShutdownDeadline);
        });
    }

    fn finished_shutdown(&self) -> bool {
        self.phase == DaemonPhase::ShuttingDown
            && self.scheduler.is_idle()
            && self.units.values().all(|unit| unit.process.is_none())
    }

    fn is_up(&self, key: &str) -> bool {
        self.units
            .get(key)
            .is_some_and(|unit| !unit.state.is_down())
    }

    fn is_live(&self, key: &str, unit: &UnitRuntime) -> bool {
        !unit.state.is_down()
            || self
                .scheduler
                .job(key)
                .is_some_and(|job| job.kind != JobKind::Stop)
    }

    fn settle(&mut self) {
        loop {
            let world = runtime::world(&self.units);
            let sends = self.scheduler.step(&world);
            if sends.is_empty() {
                return;
            }
            for (unit, event) in sends {
                self.deliver(&unit, event);
            }
        }
    }

    fn publish_changes(&mut self) {
        let names: Vec<String> = self.units.keys().cloned().collect();
        for name in names {
            self.publish(&name);
        }
    }

    pub(super) fn publish(&mut self, name: &str) {
        let job = self.scheduler.job(name).map(|job| job.kind);
        let Some(unit) = self.units.get_mut(name) else {
            return;
        };
        let published = (
            unit.state.public(),
            job,
            unit.state.reason().map(str::to_string),
        );
        if unit.published.as_ref() == Some(&published) {
            return;
        }
        self.unsent.push(Event::State {
            unit: name.to_string(),
            state: published.0,
            job: published.1,
            reason: published.2.clone(),
        });
        unit.published = Some(published);
    }
}
