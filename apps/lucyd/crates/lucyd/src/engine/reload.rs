use std::collections::BTreeSet;

use lucyd_proto::{Event, JobKind, UnitKind};

use super::runtime::world;
use super::{Engine, Input, ReplySender, UnitRuntime};
use crate::environment::{self, Environment};
use crate::name::UnitName;
use crate::plan::{running_dependents, stop_set};
use crate::registry::Registry;
use crate::scheduler::Scheduler;
use crate::spec::ArgKind;

fn stays_up(scheduler: &Scheduler, key: &str, unit: &UnitRuntime) -> bool {
    let stopping = scheduler
        .job(key)
        .is_some_and(|job| job.kind == JobKind::Stop);
    !unit.state.is_down() && !stopping
}

/// Modules that left the catalog or that lucyd can no longer read. Not the robots: a typo in
/// the manifest of a real one must not cut its firmware bridges.
fn lost_modules(before: &Registry, now: &Registry) -> BTreeSet<String> {
    before
        .modules
        .iter()
        .filter(|module| module.module_type != "robot" && now.module(&module.id).is_none())
        .map(|module| module.id.clone())
        .collect()
}

impl Engine {
    pub(super) fn begin_reload(&self, reply: ReplySender) {
        let workspace = self.registry.workspace.clone();
        let inputs = self.inputs.clone();
        tokio::spawn(async move {
            let environment = environment::activated(&workspace).await;
            let _ = inputs.send(Input::Reload { environment, reply });
        });
    }

    pub(super) fn reload(
        &mut self,
        environment: Result<Environment, String>,
    ) -> Result<(), String> {
        self.accepting()?;
        let environment = environment?;
        let registry = Registry::load(&self.registry.workspace)
            .map_err(|e| e.to_string())?
            .with_removed_since(&self.registry);
        self.environment = environment;
        let changed_types = registry.module_types_changed_since(&self.registry);
        let lost = lost_modules(&self.registry, &registry);
        self.registry = registry;
        self.restore_instance_parameters();
        self.refresh_idle_units();
        self.load_plain_units();
        self.stop_units_of_absent_modules(&lost);
        self.start_new_members_of_running_targets();
        self.restart_units_reading(&changed_types);
        let _ = self.events.send(Event::Reloaded);
        Ok(())
    }

    fn restore_instance_parameters(&mut self) {
        for (instance, entry) in &self.instances {
            self.registry
                .set_instance_args(instance, Some(entry.args.clone()));
            for (unit_key, claim) in &entry.port_of {
                self.registry
                    .set_instance_port(unit_key, Some(claim.port()));
            }
        }
    }

    fn refresh_idle_units(&mut self) {
        let idle: Vec<UnitName> = self
            .units
            .iter()
            .filter(|(key, unit)| unit.state.is_down() && self.scheduler.job(key).is_none())
            .map(|(_, unit)| unit.def.name.clone())
            .collect();
        for name in idle {
            let key = name.to_string();
            match self.registry.instantiate(&name) {
                Ok(def) => self.refresh(&key, def),
                Err(_) => {
                    self.units.remove(&key);
                }
            }
        }
    }

    fn stop_units_of_absent_modules(&mut self, lost: &BTreeSet<String>) {
        let world = world(&self.units);
        let stopped: BTreeSet<String> = self
            .units
            .iter()
            .filter(|(key, unit)| {
                let name = &unit.def.name;
                self.is_live(key, unit)
                    && (lost.contains(&name.module) || self.lost_its_module(name))
            })
            .flat_map(|(key, _)| running_dependents(key, &world))
            .flat_map(|root| stop_set(&root, &world))
            .collect();
        for key in stopped {
            self.scheduler.stop(&key, None);
        }
    }

    fn lost_its_module(&self, name: &UnitName) -> bool {
        let Ok((_, spec)) = self.registry.lookup(name) else {
            return self.registry.absent.contains_key(&name.module);
        };
        let acts_on_the_catalog = spec
            .args
            .iter()
            .any(|arg| arg.kind == ArgKind::CatalogModule);
        let args = name
            .instance
            .as_ref()
            .and_then(|instance| self.registry.instance_args(instance))
            .unwrap_or_default();
        !acts_on_the_catalog
            && args
                .iter()
                .any(|arg| self.registry.absent.contains_key(arg))
    }

    fn start_new_members_of_running_targets(&mut self) {
        let mut joining = BTreeSet::new();
        for (key, unit) in &mut self.units {
            if unit.def.kind != UnitKind::Target || !stays_up(&self.scheduler, key, unit) {
                continue;
            }
            let Ok(mut fresh) = self.registry.instantiate(&unit.def.name) else {
                continue;
            };
            let may_move = unit
                .def
                .name
                .instance
                .as_ref()
                .and_then(|instance| self.instances.get(instance))
                .is_some_and(|entry| entry.no_relaunch);
            if may_move {
                // A program just written could move the robot: it waits for the next start.
                let known: Vec<UnitName> = unit.def.members().cloned().collect();
                fresh.retain_members(|member| {
                    known.contains(member)
                        || !self.registry.module(&member.module).is_some_and(|m| m.user)
                });
            }
            let old = std::mem::replace(&mut unit.def, fresh);
            joining.extend(
                unit.def
                    .members()
                    .filter(|member| !old.members().any(|known| known == *member))
                    .map(UnitName::to_string),
            );
        }
        for unit in joining {
            if let Err(error) = self.start(&unit, vec![]) {
                tracing::warn!("cannot start `{unit}` after the reload: {error}");
            }
        }
    }

    fn restart_units_reading(&mut self, changed_types: &BTreeSet<String>) {
        let readers: Vec<String> = self
            .units
            .iter()
            .filter(|(key, unit)| stays_up(&self.scheduler, key, unit))
            .filter(|(_, unit)| {
                self.registry.lookup(&unit.def.name).is_ok_and(|(_, spec)| {
                    spec.restart_on
                        .iter()
                        .any(|module_type| changed_types.contains(module_type))
                })
            })
            .map(|(key, _)| key.clone())
            .collect();
        for unit in readers {
            if let Err(error) = self.restart(&unit) {
                tracing::warn!("cannot restart `{unit}` after the reload: {error}");
            }
        }
    }
}
