use std::collections::BTreeSet;
use std::time::UNIX_EPOCH;

use lucyd_proto::{
    ActiveState, ArgInfo, DepNode, Dependencies, ModuleInfo, Relation, TimerDetail, UnitDetail,
    UnitSummary,
};

use super::Engine;
use crate::graph::dependents;
use crate::manifest::ModuleManifest;
use crate::name::UnitName;
use crate::spec::UnitSpec;
use crate::unit::UnitDef;

const LOG_TAIL: usize = 200;

impl Engine {
    pub(super) fn modules_report(&self) -> Vec<ModuleInfo> {
        self.registry
            .modules
            .iter()
            .map(|module| ModuleInfo {
                id: module.id.clone(),
                name: module.name.clone(),
                module_type: module.module_type.clone(),
                path: module.rel_path.clone(),
                units: self.module_units(module),
            })
            .collect()
    }

    pub(super) fn detail_report(&self, unit: &str) -> Result<UnitDetail, String> {
        let name = UnitName::parse(unit).map_err(|e| e.to_string())?;
        if name.is_bare_template() {
            let (module, spec) = self.registry.lookup(&name).map_err(|e| e.to_string())?;
            let args = self.registry.argument_infos(module, spec);
            return Ok(template_detail(&name, module, spec, args));
        }
        let key = name.to_string();
        if let Some(reason) = self.invalid.get(&key) {
            return Err(reason.clone());
        }
        let def = match self.units.get(&key) {
            Some(runtime) => runtime.def.clone(),
            None => self
                .registry
                .instantiate(&name)
                .map_err(|e| e.to_string())?,
        };
        let runtime = self.units.get(&key);
        let found = dependents(&name, self.units.values().map(|u| &u.def));
        Ok(UnitDetail {
            summary: self.summary(&def.name, &def),
            exec: def.exec.clone(),
            cwd: Some(def.cwd.to_string_lossy().into_owned()),
            pid: runtime.and_then(|u| u.process.as_ref()).map(|p| p.pid()),
            since_unix_ms: runtime
                .and_then(|u| u.since.duration_since(UNIX_EPOCH).ok())
                .map(|d| d.as_millis() as u64),
            exit_code: runtime.and_then(|u| u.exit_code),
            reason: runtime.and_then(|u| u.state.reason().map(str::to_string)),
            timer: def.timer.as_ref().map(|timer| TimerDetail {
                unit: timer.unit.to_string(),
                on_active_ms: millis(timer.on_active),
                on_unit_active_ms: millis(timer.on_unit_active),
                on_unit_inactive_ms: millis(timer.on_unit_inactive),
                next_unix_ms: runtime
                    .and_then(|u| u.next_fire)
                    .and_then(|at| at.duration_since(UNIX_EPOCH).ok())
                    .map(|d| d.as_millis() as u64),
            }),
            dependencies: Dependencies {
                requires: strings(&def.requires),
                wants: strings(&def.wants),
                after: strings(&def.after),
                before: strings(&def.before),
                required_by: found.required_by,
                wanted_by: found.wanted_by,
            },
            logs: runtime.map(|u| u.log.tail(LOG_TAIL)).unwrap_or_default(),
        })
    }

    pub(super) fn tree_report(&self, unit: &str) -> Result<DepNode, String> {
        let name = UnitName::parse(unit).map_err(|e| e.to_string())?;
        let mut seen = BTreeSet::new();
        Ok(self.tree_node(&name, None, &mut seen))
    }

    fn tree_node(
        &self,
        name: &UnitName,
        relation: Option<Relation>,
        seen: &mut BTreeSet<String>,
    ) -> DepNode {
        let key = name.to_string();
        let state = self.state_of(&key);
        if !seen.insert(key.clone()) {
            return DepNode {
                name: key,
                relation,
                state,
                repeated: true,
                children: vec![],
            };
        }
        let def = match self.units.get(&key) {
            Some(runtime) => Some(runtime.def.clone()),
            None => self.registry.instantiate(name).ok(),
        };
        let children = def
            .map(|def| {
                let requires = def.requires.iter().map(|r| (r, Relation::Requires));
                let wants = def.wants.iter().map(|w| (w, Relation::Wants));
                requires
                    .chain(wants)
                    .map(|(child, relation)| self.tree_node(child, Some(relation), seen))
                    .collect()
            })
            .unwrap_or_default();
        DepNode {
            name: key,
            relation,
            state,
            repeated: false,
            children,
        }
    }

    fn module_units(&self, module: &ModuleManifest) -> Vec<UnitSummary> {
        let mut units = Vec::new();
        for (key, spec) in &module.units {
            let Ok(name) = UnitName::from_key(&module.id, key) else {
                continue;
            };
            units.push(UnitSummary {
                name: name.to_string(),
                module: module.id.clone(),
                kind: spec.kind,
                state: self.state_of(&name.to_string()),
                template: name.template,
                instance_of: None,
                job: None,
                description: spec.description.clone(),
                unavailable: if name.template {
                    self.registry.unavailable(&name)
                } else {
                    None
                },
                tags: spec.tags.clone(),
                args: self.registry.argument_infos(module, spec),
            });
            if name.template {
                let template = name.to_string();
                units.extend(
                    self.units
                        .values()
                        .filter(|u| u.def.name.template && u.def.name.template_name() == template)
                        .map(|u| self.summary(&u.def.name, &u.def)),
                );
            }
        }
        units
    }

    fn summary(&self, name: &UnitName, def: &UnitDef) -> UnitSummary {
        let key = name.to_string();
        UnitSummary {
            name: key.clone(),
            module: name.module.clone(),
            kind: def.kind,
            state: self.state_of(&key),
            template: false,
            instance_of: name.instance.as_ref().map(|_| name.template_name()),
            job: self.scheduler.job(&key).map(|job| job.kind),
            description: def.description.clone(),
            unavailable: None,
            tags: self.registry.tags(name).to_vec(),
            args: vec![],
        }
    }

    fn state_of(&self, key: &str) -> ActiveState {
        if self.invalid.contains_key(key) {
            return ActiveState::Failed;
        }
        self.units
            .get(key)
            .map_or(ActiveState::Inactive, |unit| unit.state.public())
    }
}

fn template_detail(
    name: &UnitName,
    module: &ModuleManifest,
    spec: &UnitSpec,
    args: Vec<ArgInfo>,
) -> UnitDetail {
    UnitDetail {
        summary: UnitSummary {
            name: name.to_string(),
            module: module.id.clone(),
            kind: spec.kind,
            state: ActiveState::Inactive,
            template: true,
            instance_of: None,
            job: None,
            description: spec.description.clone(),
            unavailable: None,
            tags: spec.tags.clone(),
            args,
        },
        exec: spec.exec.clone(),
        cwd: spec.cwd.clone(),
        pid: None,
        since_unix_ms: None,
        exit_code: None,
        reason: None,
        timer: None,
        dependencies: Dependencies {
            requires: spec.requires.clone(),
            wants: spec.wants.clone(),
            after: spec.after.clone(),
            before: spec.before.clone(),
            required_by: vec![],
            wanted_by: vec![],
        },
        logs: vec![],
    }
}

fn millis(duration: Option<std::time::Duration>) -> Option<u64> {
    duration.map(|d| d.as_millis() as u64)
}

fn strings(names: &[UnitName]) -> Vec<String> {
    names.iter().map(ToString::to_string).collect()
}
