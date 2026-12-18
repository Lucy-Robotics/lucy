use std::collections::{BTreeMap, HashSet};
use std::ops::RangeInclusive;

use lucyd_proto::{ActiveState, DaemonPhase, Event, JobKind};

use super::runtime::{world, UnitRuntime};
use super::snapshot::{self, InstanceSnapshot, SnapshotUnit};
use super::{Engine, InstanceEntry};
use crate::graph::{closure, start_order};
use crate::name::UnitName;
use crate::plan::{restart_set, stop_set};
use crate::registry::Registry;
use crate::unit::UnitDef;

/// Dedicated range for per-instance TCP ports allocated by lucyd (`%p`).
/// The real bind happens in the unit's process; `ready` stays the source of truth.
const PORT_RANGE: RangeInclusive<u16> = 21000..=21999;

/// What `record_instance` will record once every check passed.
struct InstancePlan {
    exclusive: Vec<String>,
    port_of: BTreeMap<String, u16>,
    /// Ports to write into the registry, per declaring unit.
    assigned: Vec<(String, u16)>,
}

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

    fn check_exclusive_tags(&self, name: &UnitName, instance: &str) -> Result<(), String> {
        let members = self.registry.members_of(name).map_err(|e| e.to_string())?;
        let exclusive: BTreeMap<&String, &String> = members
            .iter()
            .filter_map(|key| UnitName::parse(key).ok().map(|unit| (key, unit)))
            .flat_map(|(key, unit)| {
                self.registry
                    .tags(&unit)
                    .iter()
                    .filter(|tag| self.registry.exclusive_tags.contains(*tag))
                    .map(move |tag| (tag, key))
                    .collect::<Vec<_>>()
            })
            .collect();
        if exclusive.is_empty() {
            return Ok(());
        }
        for (key, runtime) in &self.units {
            let other = &runtime.def.name;
            let starting = self
                .scheduler
                .job(key)
                .is_some_and(|job| job.kind != JobKind::Stop);
            let running = starting
                || !matches!(
                    runtime.state.public(),
                    ActiveState::Inactive | ActiveState::Failed
                );
            if members.contains(key) || other.instance.as_deref() != Some(instance) || !running {
                continue;
            }
            let tags = self.registry.tags(other);
            let Some((tag, member)) = exclusive.iter().find(|(tag, _)| tags.contains(tag)) else {
                continue;
            };
            let part_of_other = self
                .registry
                .members_of(other)
                .is_ok_and(|theirs| theirs.contains(*member));
            if !part_of_other {
                return Err(format!(
                    "{key} runs in instance `{instance}` and tag `{tag}` is exclusive: stop it first"
                ));
            }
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
        // Gather the resources from the specs, per unit (the argument is known, the
        // ports are not allocated yet: `%p` in exec/ready must not expand here). The
        // argument has to be in the registry for the expansion, so it is put back if
        // any check refuses the start: nothing stays recorded after a refusal.
        let previous_arg = self.registry.instance_arg(&instance).map(str::to_string);
        self.registry
            .set_instance_arg(&instance, effective_arg.clone());
        let plan = match self.plan_instance(name, &instance, &recorded) {
            Ok(plan) => plan,
            Err(error) => {
                self.registry.set_instance_arg(&instance, previous_arg);
                return Err(error);
            }
        };
        for (unit_key, port) in plan.assigned {
            self.registry.set_instance_port(&unit_key, Some(port));
        }
        let (exclusive, port_of) = (plan.exclusive, plan.port_of);
        self.instances.insert(
            instance.clone(),
            InstanceEntry {
                arg: effective_arg,
                port_of: port_of.clone(),
                exclusive,
            },
        );
        self.write_zenoh_client_config(&instance, &port_of);
        Ok(())
    }

    /// Runs every check that can refuse the start of `name` (resources, exclusive
    /// conflicts, port allocation) and returns the exclusive resources, the port of
    /// each declaring unit and the ports to record, without recording anything.
    fn plan_instance(
        &self,
        name: &UnitName,
        instance: &str,
        recorded: &InstanceEntry,
    ) -> Result<InstancePlan, String> {
        self.check_exclusive_tags(name, instance)?;
        let gathered = self
            .registry
            .resources_of(name)
            .map_err(|e| e.to_string())?;
        let mut exclusive: Vec<String> = recorded.exclusive.clone();
        for resources in gathered.values() {
            for value in &resources.exclusive {
                if !exclusive.contains(value) {
                    exclusive.push(value.clone());
                }
            }
        }
        for (other, entry) in &self.instances {
            if other == instance {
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
        // One port set per declaring unit; recorded ports are reused on relaunch.
        let mut port_of = recorded.port_of.clone();
        // Ports of the other instances, plus the ones handed out in this loop, so two
        // units of one instance never share a port (even from a stale snapshot).
        let mut reserved: HashSet<u16> = self
            .instances
            .iter()
            .filter(|(other, _)| other.as_str() != instance)
            .flat_map(|(_, entry)| entry.ports())
            .collect();
        let mut assigned = Vec::new();
        for (unit_key, resources) in &gathered {
            let count = resources.tcp_ports as usize;
            if count == 0 {
                continue;
            }
            let ports =
                self.allocate_ports(instance, count, port_of.get(unit_key).copied(), &reserved)?;
            port_of.insert(unit_key.clone(), ports[0]);
            reserved.extend(ports.iter().copied());
            assigned.push((unit_key.clone(), ports[0]));
        }
        Ok(InstancePlan {
            exclusive,
            port_of,
            assigned,
        })
    }

    /// When the instance runs a zenoh router (`*.zenohd@<instance>`), write the
    /// router and client configs under `%t/%i/`: the router reads
    /// `ZENOH_ROUTER_CONFIG_URI`, the other units `ZENOH_SESSION_CONFIG_URI`
    /// (spike 0.1: the router must not keep its default :7447 listener, and the
    /// ros2 daemon must be bypassed with --no-daemon).
    fn write_zenoh_client_config(&self, instance: &str, port_of: &BTreeMap<String, u16>) {
        let Some((_, port)) = port_of
            .iter()
            .find(|(unit_key, _)| unit_key.ends_with(&format!(".zenohd@{instance}")))
        else {
            return;
        };
        let dir = self.registry.runtime.join(instance);
        // rmw_zenoh publishes with a sequenced cache (transient_local topics, ros2_control's
        // introspection) and zenoh refuses to create it unless timestamping is on. A custom
        // session config replaces rmw_zenoh's default one, so it must repeat the setting.
        let timestamping = serde_json::json!({
            "enabled": { "router": true, "peer": true, "client": true }
        });
        let router = serde_json::json!({
            "mode": "router",
            "listen": { "endpoints": [format!("tcp/127.0.0.1:{port}")] },
            "scouting": { "multicast": { "enabled": false } },
            "timestamping": timestamping
        });
        let client = serde_json::json!({
            "mode": "peer",
            "connect": { "endpoints": [format!("tcp/127.0.0.1:{port}")] },
            "scouting": { "multicast": { "enabled": false } },
            "timestamping": timestamping
        });
        let write = |name: &str, config: &serde_json::Value| {
            std::fs::write(dir.join(name), config.to_string())
        };
        if let Err(error) = std::fs::create_dir_all(&dir)
            .and_then(|_| write("zenoh_router.json", &router))
            .and_then(|_| write("zenoh_client.json", &client))
        {
            tracing::warn!("cannot write zenoh configs for `{instance}`: {error}");
        }
    }

    /// Allocates `count` tcp ports for one unit of the instance, preferring the
    /// recorded one. The bind check is best effort: the unit's own bind (and its
    /// `ready`) is the source of truth.
    fn allocate_ports(
        &self,
        instance: &str,
        count: usize,
        preferred: Option<u16>,
        taken: &HashSet<u16>,
    ) -> Result<Vec<u16>, String> {
        if count == 0 {
            return Ok(Vec::new());
        }
        let mut ports: Vec<u16> = Vec::new();
        // The recorded port is trusted (it was ours; on relaunch the leftover
        // process was just reaped). Fresh ports are probed before being handed out.
        if let Some(port) = preferred {
            if PORT_RANGE.contains(&port) && !taken.contains(&port) {
                ports.push(port);
            }
        }
        for port in PORT_RANGE {
            if ports.len() == count {
                break;
            }
            if !taken.contains(&port) && !ports.contains(&port) && port_free(port) {
                ports.push(port);
            }
        }
        if ports.len() < count {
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
            .filter(|(key, unit)| !unit.state.is_down() || self.scheduler.job(key).is_some())
            .filter_map(|(key, _)| UnitName::parse(key).ok().and_then(|n| n.instance))
            .collect();
        let released: Vec<String> = self
            .instances
            .keys()
            .filter(|instance| !busy.contains(instance))
            .cloned()
            .collect();
        for instance in released {
            let entry = self.instances.remove(&instance).unwrap_or_default();
            self.registry.set_instance_arg(&instance, None);
            for unit_key in entry.port_of.keys() {
                self.registry.set_instance_port(unit_key, None);
            }
        }
    }

    /// What the panel shows for multi-robot: running instances with arg and ports.
    pub(super) fn instances_report(&self) -> Vec<lucyd_proto::InstanceInfo> {
        use lucyd_proto::{InstanceInfo, InstancePort};
        let mut instances: Vec<InstanceInfo> = self
            .instances
            .iter()
            .map(|(instance, entry)| InstanceInfo {
                instance: instance.clone(),
                arg: entry.arg.clone(),
                ports: entry
                    .port_of
                    .iter()
                    .map(|(unit, port)| InstancePort {
                        unit: unit.clone(),
                        port: *port,
                    })
                    .collect(),
            })
            .collect();
        instances.sort_by(|a, b| a.instance.cmp(&b.instance));
        instances
    }

    /// Writes `.lucy/run/instances.json` so a daemon restart can relaunch instances.
    pub(super) fn write_snapshot(&self) {
        let instances: Vec<InstanceSnapshot> = self
            .instances
            .iter()
            .filter_map(|(instance, entry)| {
                let live: Vec<_> = self
                    .units
                    .iter()
                    .filter(|(key, unit)| {
                        unit.def.name.instance.as_deref() == Some(instance.as_str())
                            && self.is_live(key, unit)
                    })
                    .collect();
                if live.is_empty() {
                    return None;
                }
                let relaunch = live.iter().all(|(_, unit)| unit.def.relaunch);
                let units: Vec<SnapshotUnit> = live
                    .iter()
                    .map(|(key, unit)| SnapshotUnit {
                        name: (*key).clone(),
                        pid: unit.process.as_ref().map(|process| process.pid()),
                        started: unit
                            .process
                            .as_ref()
                            .and_then(|process| snapshot::start_time(process.pid())),
                    })
                    .collect();
                Some(InstanceSnapshot {
                    instance: instance.clone(),
                    arg: entry.arg.clone(),
                    port_of: entry.port_of.clone(),
                    exclusive: entry.exclusive.clone(),
                    boot_id: snapshot::boot_id(),
                    relaunch,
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
        if !snapshot::kill_leftovers(&entries) {
            tracing::warn!("snapshot is from another boot: nothing reaped, nothing relaunched");
            snapshot::clear(&self.registry.runtime);
            return;
        }
        for entry in entries {
            if !entry.relaunch {
                tracing::warn!(
                    "instance `{}` does not relaunch after a crash: left stopped",
                    entry.instance
                );
                continue;
            }
            self.instances.insert(
                entry.instance.clone(),
                InstanceEntry {
                    arg: entry.arg.clone(),
                    port_of: entry.port_of.clone(),
                    exclusive: entry.exclusive.clone(),
                },
            );
            self.registry
                .set_instance_arg(&entry.instance, entry.arg.clone());
            for (unit_key, port) in &entry.port_of {
                self.registry.set_instance_port(unit_key, Some(*port));
            }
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
            // A stopped instance forgot its argument: restarting would expand `%a` to the
            // instance name. Make the caller say which argument to start it with.
            if let Ok(name) = UnitName::parse(&key) {
                if let Some(instance) = &name.instance {
                    let needs_arg = self
                        .registry
                        .lookup(&name)
                        .map(|(_, spec)| spec.arg.is_some())
                        .unwrap_or(false);
                    if needs_arg && !self.instances.contains_key(instance) {
                        return Err(format!(
                            "instance `{instance}` is stopped: start it again with its argument"
                        ));
                    }
                }
            }
            return self.start(&key, None);
        }
        for name in restart_set(&key, &world(&self.units)) {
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
            self.registry.set_instance_arg(&instance, entry.arg);
            for (unit_key, port) in entry.port_of {
                self.registry.set_instance_port(&unit_key, Some(port));
            }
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
