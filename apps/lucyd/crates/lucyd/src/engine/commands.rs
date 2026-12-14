use std::collections::BTreeMap;

use lucyd_proto::{DaemonPhase, Event};

use super::runtime::{world, UnitRuntime};
use super::Engine;
use crate::graph::{closure, start_order};
use crate::name::UnitName;
use crate::plan::{running_dependents, stop_set};
use crate::registry::Registry;
use crate::unit::UnitDef;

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

    pub(super) fn start(&mut self, unit: &str) -> Result<(), String> {
        self.accepting()?;
        let name = UnitName::parse(unit).map_err(|e| e.to_string())?;
        let defs = self.closure_of(&name)?;
        start_order(&defs).map_err(|e| e.to_string())?;
        for (key, def) in defs {
            self.refresh(&key, def);
            self.scheduler.start(&key);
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
            return self.start(&key);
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
