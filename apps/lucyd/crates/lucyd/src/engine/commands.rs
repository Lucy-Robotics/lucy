use std::collections::{BTreeMap, HashSet};
use std::ops::RangeInclusive;

use lucyd_proto::{DaemonPhase, JobKind, UnitKind};

use super::runtime::{world, UnitRuntime};
use super::snapshot::{self, InstanceSnapshot, SnapshotUnit};
use super::{Engine, InstanceEntry};
use crate::environment::Environment;
use crate::graph::{closure, start_order};
use crate::name::{StartRequest, UnitName};
use crate::plan::{restart_set, stop_set};
use crate::unit::UnitDef;

/// Dedicated range for per-instance TCP ports allocated by lucyd (`%p`).
/// The real bind happens in the unit's process; `ready` stays the source of truth.
const PORT_RANGE: RangeInclusive<u16> = 21000..=21999;

/// What `record_instance` will record once every check passed.
struct InstancePlan {
    exclusive: Vec<String>,
    port_of: BTreeMap<String, u16>,
}

pub(super) const ZENOH_CLIENT: &str = "zenoh_client.json";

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

    /// Queues the start of `unit` and returns its name: with a bare template or
    /// `<template>@<arg>:<arg>`, the instance is worked out from the arguments.
    pub(super) fn start(&mut self, unit: &str, args: Vec<String>) -> Result<String, String> {
        self.accepting()?;
        let request = StartRequest::parse(unit).map_err(|e| e.to_string())?;
        let given = match (request.args.is_empty(), args.is_empty()) {
            (false, false) => {
                return Err(format!(
                    "`{unit}` already holds its arguments: give them after `@` or apart (`--arg`), not both"
                ))
            }
            (false, true) => request.args,
            (true, _) => args,
        };
        let (name, args) = self
            .registry
            .resolve_start(&request.name, given)
            .map_err(|e| e.to_string())?;
        let Some(instance) = name.instance.clone() else {
            return self.queue(&name);
        };
        let previous = self.instances.get(&instance).cloned();
        let queued = self
            .record_instance(&name, &instance, args)
            .and_then(|_| self.queue(&name));
        match queued {
            Ok(_) => self.write_zenoh_client_config(&instance),
            // Nothing stays recorded after a refusal, even when the instance runs.
            Err(_) => self.set_entry(&instance, previous),
        }
        queued
    }

    fn queue(&mut self, name: &UnitName) -> Result<String, String> {
        let defs = self.closure_of(name)?;
        start_order(&defs).map_err(|e| e.to_string())?;
        if defs.values().any(|def| !def.relaunch) {
            let instance = name.instance.as_ref();
            if let Some(entry) = instance.and_then(|name| self.instances.get_mut(name)) {
                entry.no_relaunch = true;
            }
        }
        for (key, def) in defs {
            self.refresh(&key, def);
            self.scheduler.start(&key);
        }
        Ok(name.to_string())
    }

    /// Replaces what is recorded for the instance, here and in the registry.
    fn set_entry(&mut self, instance: &str, entry: Option<InstanceEntry>) {
        let old = self.instances.remove(instance).unwrap_or_default();
        for unit_key in old.port_of.keys() {
            self.registry.set_instance_port(unit_key, None);
        }
        let args = entry.as_ref().map(|entry| entry.args.clone());
        self.registry.set_instance_args(instance, args);
        if let Some(entry) = entry {
            for (unit_key, port) in &entry.port_of {
                self.registry.set_instance_port(unit_key, Some(*port));
            }
            self.instances.insert(instance.to_string(), entry);
        }
    }

    /// Records the arguments of the instance (`%1`, `%2`, ...) and allocates its tcp ports
    /// (`%p`). Refuses an exclusive resource held by another instance; the caller puts the
    /// previous entry back.
    fn record_instance(
        &mut self,
        name: &UnitName,
        instance: &str,
        args: Vec<String>,
    ) -> Result<(), String> {
        // The checks below expand the units, so the arguments must be in the registry.
        self.registry
            .set_instance_args(instance, Some(args.clone()));
        let args = self
            .registry
            .with_member_defaults(name, args)
            .map_err(|e| e.to_string())?;
        self.registry
            .set_instance_args(instance, Some(args.clone()));
        let recorded = self.instances.get(instance).cloned().unwrap_or_default();
        let plan = self.plan_instance(name, instance, &recorded)?;
        let entry = InstanceEntry {
            args,
            port_of: plan.port_of,
            exclusive: plan.exclusive,
            env: recorded.env.clone(),
            no_relaunch: recorded.no_relaunch,
        };
        self.set_entry(instance, Some(entry));
        let env = self.plan_env(name, instance, &recorded.env)?;
        if let Some(entry) = self.instances.get_mut(instance) {
            entry.no_relaunch |= !env.is_empty();
            entry.env = env;
        }
        Ok(())
    }

    fn plan_env(
        &self,
        name: &UnitName,
        instance: &str,
        recorded: &Environment,
    ) -> Result<Environment, String> {
        let of_instance = |def: &UnitDef| def.name.instance.as_deref() == Some(instance);
        let is_target = |def: &UnitDef| of_instance(def) && def.kind == UnitKind::Target;
        let stops = |key: &str| {
            let job = self.scheduler.job(key);
            job.is_some_and(|job| job.kind == JobKind::Stop)
        };
        let live = self
            .units
            .iter()
            .filter(|(key, unit)| of_instance(&unit.def) && self.is_live(key, unit));
        let (stopping, kept): (Vec<_>, Vec<_>) = live.partition(|(key, _)| stops(key));
        let started = self.closure_of(name)?;
        let targets: Vec<&UnitDef> = kept
            .iter()
            .map(|(_, unit)| &unit.def)
            .filter(|def| is_target(def))
            .collect();
        let env: Environment = targets
            .iter()
            .copied()
            .chain(started.values().filter(|def| is_target(def)))
            .flat_map(|def| def.env.clone())
            .collect();
        if env != *recorded && !(stopping.is_empty() && targets.is_empty()) {
            return Err(format!(
                "instance `{instance}` runs with another `env` than `{name}`: stop it first"
            ));
        }
        Ok(env)
    }

    /// Runs every check that can refuse the start of `name` (resources, exclusive
    /// conflicts, port allocation) and returns the exclusive resources, the port of
    /// each declaring unit, without recording anything.
    fn plan_instance(
        &self,
        name: &UnitName,
        instance: &str,
        recorded: &InstanceEntry,
    ) -> Result<InstancePlan, String> {
        self.check_exclusive_claims(name, instance)?;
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
        for (unit_key, resources) in &gathered {
            let count = resources.tcp_ports as usize;
            if count == 0 {
                continue;
            }
            let preferred = recorded.port_of.get(unit_key).copied();
            let ports =
                self.allocate_ports(instance, count, preferred, &reserved, &recorded.ports())?;
            port_of.insert(unit_key.clone(), ports[0]);
            reserved.extend(ports.iter().copied());
        }
        Ok(InstancePlan { exclusive, port_of })
    }

    pub(super) fn zenoh_router_port(&self, instance: &str) -> Option<u16> {
        let router = format!(".zenohd@{instance}");
        self.instances
            .get(instance)?
            .port_of
            .iter()
            .find_map(|(unit, port)| unit.ends_with(&router).then_some(*port))
    }

    /// When the instance runs a zenoh router (`*.zenohd@<instance>`), write the
    /// router and client configs under `%t/%i/`: the router reads
    /// `ZENOH_ROUTER_CONFIG_URI`, the other units `ZENOH_SESSION_CONFIG_URI`
    /// (spike 0.1: the router must not keep its default :7447 listener, and the
    /// ros2 daemon must be bypassed with --no-daemon).
    fn write_zenoh_client_config(&self, instance: &str) {
        let Some(port) = self.zenoh_router_port(instance) else {
            return;
        };
        let dir = self.registry.runtime.join(instance);
        // rmw_zenoh publishes with a sequenced cache (transient_local topics, ros2_control's
        // introspection) and zenoh refuses to create it unless timestamping is on. A custom
        // session config replaces rmw_zenoh's default one, so it must repeat the setting.
        let timestamping = serde_json::json!({
            "enabled": { "router": true, "peer": true, "client": true }
        });
        // Off in rmw_zenoh's default config too: on a busy computer zenoh gives up on a buffer it
        // shares, so a latched message such as /robot_description is lost for each new subscriber.
        let transport = serde_json::json!({ "shared_memory": { "enabled": false } });
        let router = serde_json::json!({
            "mode": "router",
            "listen": { "endpoints": [format!("tcp/127.0.0.1:{port}")] },
            "scouting": { "multicast": { "enabled": false } },
            "timestamping": timestamping,
            "transport": transport
        });
        // Same as rmw_zenoh's default: listening on every interface makes the nodes try each
        // other's LAN and virtual addresses, which stalls discovery for 10 s on Windows.
        let client = serde_json::json!({
            "mode": "peer",
            "connect": { "endpoints": [format!("tcp/127.0.0.1:{port}")] },
            "listen": { "endpoints": ["tcp/127.0.0.1:0"] },
            "scouting": { "multicast": { "enabled": false } },
            "timestamping": timestamping,
            "transport": transport
        });
        let write = |name: &str, config: &serde_json::Value| {
            std::fs::write(dir.join(name), config.to_string())
        };
        if let Err(error) = std::fs::create_dir_all(&dir)
            .and_then(|_| write("zenoh_router.json", &router))
            .and_then(|_| write(ZENOH_CLIENT, &client))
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
        recorded: &[u16],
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
            let used = taken.contains(&port) || recorded.contains(&port) || ports.contains(&port);
            if !used && port_free(port) {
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
            self.set_entry(&instance, None);
        }
    }

    /// What the panel shows for multi-robot: running instances with arguments and ports.
    pub(super) fn instances_report(&self) -> Vec<lucyd_proto::InstanceInfo> {
        use lucyd_proto::{InstanceInfo, InstancePort};
        let mut instances: Vec<InstanceInfo> = self
            .instances
            .iter()
            .map(|(instance, entry)| InstanceInfo {
                instance: instance.clone(),
                args: entry.args.clone(),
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
    pub(super) fn write_snapshot(&mut self) {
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
                let relaunch = !entry.no_relaunch && live.iter().all(|(_, unit)| unit.def.relaunch);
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
                    args: entry.args.clone(),
                    arg: None,
                    port_of: entry.port_of.clone(),
                    exclusive: entry.exclusive.clone(),
                    boot_id: snapshot::boot_id(),
                    relaunch,
                    units,
                })
            })
            .collect();
        let written = snapshot::write(&self.registry.runtime, &instances);
        if let (Err(error), false) = (&written, self.snapshot_failing) {
            tracing::error!("cannot write the snapshot, a crash would lose the units: {error}");
        }
        self.snapshot_failing = written.is_err();
    }

    /// After a crash: kill the recorded process groups, then relaunch the instances.
    /// No process re-adoption: the recorded groups are killed, the units restarted.
    pub(super) fn restore_snapshot(&mut self) -> anyhow::Result<()> {
        let entries = snapshot::read(&self.registry.runtime)?;
        if entries.is_empty() {
            return Ok(());
        }
        tracing::warn!(
            "lucyd restarted: reaping {} recorded instance(s)",
            entries.len()
        );
        if !snapshot::kill_leftovers(&entries) {
            tracing::warn!("snapshot is from another boot: nothing reaped, nothing relaunched");
            snapshot::clear(&self.registry.runtime);
            return Ok(());
        }
        for entry in entries {
            if !entry.relaunch {
                tracing::warn!(
                    "instance `{}` does not relaunch after a crash: left stopped",
                    entry.instance
                );
                continue;
            }
            let recorded = InstanceEntry {
                args: entry.args.clone(),
                port_of: entry.port_of.clone(),
                exclusive: entry.exclusive.clone(),
                env: Environment::new(),
                no_relaunch: false,
            };
            self.set_entry(&entry.instance, Some(recorded));
            for unit in &entry.units {
                if let Err(error) = self.start(&unit.name, vec![]) {
                    tracing::warn!("cannot relaunch `{}`: {error}", unit.name);
                }
            }
        }
        Ok(())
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
            // A stopped instance forgot its arguments: restarting would expand `%1` to
            // the instance name. Make the caller say what to start it with.
            if let Ok(name) = UnitName::parse(&key) {
                if let Some(instance) = &name.instance {
                    let needs_arg = self
                        .registry
                        .lookup(&name)
                        .map(|(_, spec)| !spec.args.is_empty())
                        .unwrap_or(false);
                    if needs_arg && !self.instances.contains_key(instance) {
                        return Err(format!(
                            "instance `{instance}` is stopped: start it again with its arguments"
                        ));
                    }
                }
            }
            return self.start(&key, vec![]).map(|_| ());
        }
        for name in restart_set(&key, &world(&self.units)) {
            self.scheduler.restart(&name);
        }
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

    pub(super) fn refresh(&mut self, key: &str, def: UnitDef) {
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
