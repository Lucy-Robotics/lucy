use std::collections::{BTreeMap, HashSet};
use std::ops::RangeInclusive;

use lucyd_proto::{DaemonPhase, Event};

use super::runtime::{world, UnitRuntime};
use super::snapshot::{self, InstanceSnapshot, SnapshotUnit};
use super::{Engine, InstanceEntry};
use crate::graph::{closure, start_order};
use crate::name::UnitName;
use crate::plan::{running_dependents, stop_set};
use crate::registry::{InstanceParams, Registry};
use crate::unit::UnitDef;

/// Dedicated range for per-instance TCP ports allocated by lucyd (`%p`).
/// The real bind happens in the unit's process; `ready` stays the source of truth.
const PORT_RANGE: RangeInclusive<u16> = 21000..=21999;

impl Engine {
    pub(super) fn load_plain_units(&mut self) {
        self.invalid.clear();
        let names: Vec<UnitName> = self.registry.plain_units().collect();
        for name in names {
            let key = name.to_string();
            match self.registry.instantiate(&name) {
                Ok(def) => self.refresh(&key, def),
                Err(error) => {
                    tracing::warn!("{error}");
                    self.invalid.insert(key, error.to_string());
                }
            }
        }
    }

    pub(super) fn start(&mut self, unit: &str, arg: Option<String>) -> Result<(), String> {
        self.accepting()?;
        let name = UnitName::parse(unit).map_err(|e| e.to_string())?;
        self.record_instance(&name, arg)?;
        let defs = self.closure_of(&name)?;
        start_order(&defs).map_err(|e| e.to_string())?;
        for (key, def) in defs {
            self.refresh(&key, def);
            self.scheduler.start(&key);
        }
        Ok(())
    }

    /// Records the instance argument (`%a`) and validates it against the template
    /// declaration. `arg = None` reuses the recorded argument, so `restart` and
    /// timers (which rebuild from the bare name) keep it. A *different* argument on
    /// a running instance is refused, as is an exclusive resource held by another
    /// instance. Allocates the instance's tcp ports (`%p`).
    fn record_instance(&mut self, name: &UnitName, arg: Option<String>) -> Result<(), String> {
        let Some(instance) = name.instance.clone() else {
            return match arg {
                Some(_) => Err(format!("`{name}` is not a template and takes no argument")),
                None => Ok(()),
            };
        };
        if let Some(arg) = &arg {
            let (_, spec) = self.registry.lookup(name).map_err(|e| e.to_string())?;
            if let Some(decl) = &spec.arg {
                self.registry
                    .validate_argument(&name.to_string(), decl, arg)
                    .map_err(|e| e.to_string())?;
            }
        }
        let recorded = self.instances.get(&instance).cloned().unwrap_or_default();
        let effective_arg = match (recorded.arg.clone(), arg) {
            (Some(recorded), Some(arg)) if recorded != arg => {
                return Err(format!(
                    "instance `{instance}` is already running with argument `{recorded}`"
                ));
            }
            (recorded, arg) => arg.or(recorded),
        };
        // Gather the resources from the specs (the argument is known, the port is not
        // allocated yet: `%p` in exec/ready must not be expanded at this point).
        self.registry.set_instance_params(
            &instance,
            InstanceParams {
                arg: effective_arg.clone(),
                port: recorded.ports.first().copied(),
            },
        );
        let gathered = self
            .registry
            .resources_of(name)
            .map_err(|e| e.to_string())?;
        let tcp_ports = gathered.tcp_ports;
        let exclusive = gathered.exclusive;
        for (other, entry) in &self.instances {
            if other == &instance {
                continue;
            }
            for value in &exclusive {
                if entry.exclusive.contains(value) {
                    return Err(format!(
                        "resource `{value}` is already held by instance `{other}`"
                    ));
                }
            }
        }
        let ports = self.allocate_ports(&instance, tcp_ports, &recorded.ports)?;
        self.instances.insert(
            instance.clone(),
            InstanceEntry {
                arg: effective_arg.clone(),
                ports: ports.clone(),
                exclusive,
            },
        );
        self.registry.set_instance_params(
            &instance,
            InstanceParams {
                arg: effective_arg,
                port: ports.first().copied(),
            },
        );
        Ok(())
    }

    /// Allocates `count` tcp ports for the instance, preferring the recorded ones.
    /// The bind check is best effort: the unit's own bind (and its `ready`) is the
    /// source of truth.
    fn allocate_ports(
        &self,
        instance: &str,
        count: u32,
        preferred: &[u16],
    ) -> Result<Vec<u16>, String> {
        if count == 0 {
            return Ok(Vec::new());
        }
        let taken: HashSet<u16> = self
            .instances
            .iter()
            .filter(|(other, _)| *other != instance)
            .flat_map(|(_, entry)| entry.ports.iter().copied())
            .collect();
        let mut ports: Vec<u16> = Vec::new();
        // Recorded ports are trusted (they were ours; on relaunch the leftover
        // process was just reaped). Fresh ports are probed before being handed out.
        for port in preferred {
            if ports.len() == count as usize {
                break;
            }
            if PORT_RANGE.contains(port) && !taken.contains(port) && !ports.contains(port) {
                ports.push(*port);
            }
        }
        for port in PORT_RANGE {
            if ports.len() == count as usize {
                break;
            }
            if !taken.contains(&port) && !ports.contains(&port) && port_free(port) {
                ports.push(port);
            }
        }
        if ports.len() < count as usize {
            return Err(format!(
                "no free tcp port in {PORT_RANGE:?} for instance `{instance}`"
            ));
        }
        Ok(ports)
    }

    /// Frees the instance entry once every unit `@<instance>` is down.
    pub(super) fn release_instances(&mut self) {
        let busy: Vec<String> = self
            .units
            .iter()
            .filter(|(_, unit)| !unit.state.is_down())
            .filter_map(|(key, _)| UnitName::parse(key).ok().and_then(|n| n.instance))
            .collect();
        let released: Vec<String> = self
            .instances
            .keys()
            .filter(|instance| !busy.contains(instance))
            .cloned()
            .collect();
        for instance in released {
            self.instances.remove(&instance);
            self.registry
                .set_instance_params(&instance, InstanceParams::default());
        }
    }

    /// Writes `.lucy/run/instances.json` so a daemon restart can relaunch instances.
    pub(super) fn write_snapshot(&self) {
        let instances: Vec<InstanceSnapshot> = self
            .instances
            .iter()
            .filter_map(|(instance, entry)| {
                let units: Vec<SnapshotUnit> = self
                    .units
                    .iter()
                    .filter(|(key, unit)| {
                        !unit.state.is_down()
                            && UnitName::parse(key).ok().and_then(|n| n.instance)
                                == Some(instance.clone())
                    })
                    .map(|(key, unit)| SnapshotUnit {
                        name: key.clone(),
                        pid: unit.process.as_ref().map(|process| process.pid()),
                    })
                    .collect();
                if units.is_empty() {
                    return None;
                }
                Some(InstanceSnapshot {
                    instance: instance.clone(),
                    arg: entry.arg.clone(),
                    ports: entry.ports.clone(),
                    exclusive: entry.exclusive.clone(),
                    units,
                })
            })
            .collect();
        let _ = snapshot::write(&self.registry.runtime, &instances);
    }

    /// After a crash: kill the recorded process groups, then relaunch the instances.
    /// No process re-adoption: the recorded groups are killed, the units restarted.
    pub(super) fn restore_snapshot(&mut self) {
        let entries = snapshot::read(&self.registry.runtime);
        if entries.is_empty() {
            return;
        }
        tracing::warn!(
            "lucyd restarted: reaping {} recorded instance(s)",
            entries.len()
        );
        snapshot::kill_leftovers(&entries);
        // SIGKILL is asynchronous: give the reaped groups a moment to release their
        // ports before relaunching on the recorded ones.
        std::thread::sleep(std::time::Duration::from_millis(100));
        for entry in entries {
            self.instances.insert(
                entry.instance.clone(),
                InstanceEntry {
                    arg: entry.arg.clone(),
                    ports: entry.ports.clone(),
                    exclusive: entry.exclusive.clone(),
                },
            );
            self.registry.set_instance_params(
                &entry.instance,
                InstanceParams {
                    arg: entry.arg.clone(),
                    port: entry.ports.first().copied(),
                },
            );
            for unit in &entry.units {
                if let Err(error) = self.start(&unit.name, entry.arg.clone()) {
                    tracing::warn!("cannot relaunch `{}`: {error}", unit.name);
                }
            }
        }
    }

    pub(super) fn stop(&mut self, unit: &str) -> Result<(), String> {
        let key = self.loaded(unit)?;
        for name in stop_set(&key, &world(&self.units)) {
            self.scheduler.stop(&name, None);
        }
        Ok(())
    }

    pub(super) fn restart(&mut self, unit: &str) -> Result<(), String> {
        self.accepting()?;
        let key = self.loaded(unit)?;
        if self.units[&key].state.is_down() {
            return self.start(&key, None);
        }
        for name in running_dependents(&key, &world(&self.units)) {
            self.scheduler.restart(&name);
        }
        Ok(())
    }

    pub(super) fn reload(&mut self) -> Result<(), String> {
        self.accepting()?;
        let registry = Registry::load(&self.registry.workspace).map_err(|e| e.to_string())?;
        self.registry = registry;
        // The fresh registry lost the instance params: put them back so active
        // instances keep their `%a` and `%p` when units are rebuilt from the bare name.
        let entries = self.instances.clone();
        for (instance, entry) in entries {
            self.registry.set_instance_params(
                &instance,
                InstanceParams {
                    arg: entry.arg,
                    port: entry.ports.first().copied(),
                },
            );
        }
        let idle: Vec<String> = self
            .units
            .iter()
            .filter(|(name, unit)| unit.state.is_down() && self.scheduler.job(name).is_none())
            .map(|(name, _)| name.clone())
            .collect();
        for key in idle {
            let fresh = UnitName::parse(&key)
                .ok()
                .and_then(|name| self.registry.instantiate(&name).ok());
            match fresh {
                Some(def) => self.refresh(&key, def),
                None => {
                    self.units.remove(&key);
                }
            }
        }
        self.load_plain_units();
        let _ = self.events.send(Event::Reloaded);
        Ok(())
    }

    fn closure_of(&self, name: &UnitName) -> Result<BTreeMap<String, UnitDef>, String> {
        closure(std::slice::from_ref(name), |unit| {
            match self.units.get(&unit.to_string()) {
                Some(running) if !running.state.is_down() => Ok(running.def.clone()),
                _ => self.registry.instantiate(unit),
            }
        })
        .map_err(|e| e.to_string())
    }

    fn refresh(&mut self, key: &str, def: UnitDef) {
        match self.units.get_mut(key) {
            Some(unit) if unit.state.is_down() => unit.def = def,
            Some(_) => {}
            None => {
                self.units.insert(key.to_string(), UnitRuntime::new(def));
            }
        }
    }

    fn loaded(&self, unit: &str) -> Result<String, String> {
        let key = UnitName::parse(unit)
            .map_err(|e| e.to_string())?
            .to_string();
        if self.units.contains_key(&key) {
            Ok(key)
        } else {
            Err(format!("`{unit}` is not loaded"))
        }
    }

    pub(super) fn accepting(&self) -> Result<(), String> {
        match self.phase {
            DaemonPhase::ShuttingDown => Err("lucyd is shutting down".into()),
            _ => Ok(()),
        }
    }
}

fn port_free(port: u16) -> bool {
    std::net::TcpListener::bind(("127.0.0.1", port)).is_ok()
}
