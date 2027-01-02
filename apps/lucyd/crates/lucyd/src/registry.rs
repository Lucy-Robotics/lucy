use std::path::{Path, PathBuf};

use lucyd_proto::address::runtime_dir;
use lucyd_proto::UnitKind;

use std::collections::{BTreeMap, BTreeSet, VecDeque};

use crate::arguments::fill_defaults;
use crate::claim::Claim;
use crate::graph::{closure, start_order};
use crate::manifest::{absent_modules, load_modules, ManifestError, ModuleManifest};
use crate::name::UnitName;
use crate::spec::UnitSpec;
use crate::specifier::Specifiers;
use crate::unit::{relation, Paths, Resources, UnitDef, UnitError};
use crate::wanted_by;

const CHECK_INSTANCE: &str = "check";

#[derive(Debug, Clone)]
pub struct Registry {
    pub workspace: PathBuf,
    pub runtime: PathBuf,
    pub modules: Vec<ModuleManifest>,
    /// Modules of the catalog that are not installed, with their folder.
    pub absent: BTreeMap<String, Option<PathBuf>>,
    pub exclusive_tags: BTreeSet<String>,
    broken_links: Vec<String>,
    unreadable: Vec<String>,
    /// instance name → arguments (`%1`, `%2`, ...). Read by `instantiate` so
    /// `reload`/`restart`/timers, which rebuild units from their name alone, keep them.
    instance_args: BTreeMap<String, Vec<String>>,
    /// unit key (`module.unit@instance`) → allocated tcp port (`%p` of that unit).
    instance_ports: BTreeMap<String, u16>,
    /// The arguments are the placeholders of `lucyd check`, not values to validate.
    probing: bool,
}

impl Registry {
    pub fn load(workspace: &Path) -> Result<Registry, ManifestError> {
        let (modules, unreadable) = load_modules(workspace)?;
        let registry = Registry::new(workspace, modules).with_absent(absent_modules(workspace)?);
        Ok(Registry {
            unreadable,
            ..registry
        })
    }

    pub fn with_absent(mut self, absent: BTreeMap<String, Option<PathBuf>>) -> Registry {
        self.absent = absent;
        self
    }

    /// A module of the user leaves the catalog with its folder: absent too, so that its units stop.
    /// One that only became unreadable keeps running: a typo must not cut the power of a robot.
    pub fn with_removed_since(mut self, before: &Registry) -> Registry {
        for module in &before.modules {
            if self.module(&module.id).is_none() && !module.dir.exists() {
                self.absent
                    .entry(module.id.clone())
                    .or_insert_with(|| Some(module.dir.clone()));
            }
        }
        self
    }

    pub fn new(workspace: &Path, mut modules: Vec<ModuleManifest>) -> Registry {
        let broken_links = wanted_by::link(&mut modules);
        Registry {
            workspace: workspace.to_path_buf(),
            runtime: runtime_dir(workspace),
            exclusive_tags: modules
                .iter()
                .flat_map(|module| &module.tags)
                .filter(|(_, tag)| tag.exclusive)
                .map(|(name, _)| name.clone())
                .collect(),
            broken_links,
            unreadable: Vec::new(),
            modules,
            absent: BTreeMap::new(),
            instance_args: BTreeMap::new(),
            instance_ports: BTreeMap::new(),
            probing: false,
        }
    }

    pub fn set_instance_args(&mut self, instance: &str, args: Option<Vec<String>>) {
        match args {
            Some(args) => {
                self.instance_args.insert(instance.to_string(), args);
            }
            None => {
                self.instance_args.remove(instance);
            }
        }
    }

    /// `None` when the instance does not run; it may run without arguments.
    pub fn instance_args(&self, instance: &str) -> Option<&[String]> {
        self.instance_args.get(instance).map(Vec::as_slice)
    }

    /// The arguments `name` expands with: those of its instance, then its own defaults.
    fn arguments_of(&self, name: &UnitName, spec: &UnitSpec) -> Vec<String> {
        let Some(instance) = &name.instance else {
            return vec![];
        };
        let mut args = self.instance_args(instance).unwrap_or_default().to_vec();
        fill_defaults(&mut args, spec);
        args
    }

    /// `args`, completed with the defaults declared by the units `name` starts.
    pub fn with_member_defaults(
        &self,
        name: &UnitName,
        mut args: Vec<String>,
    ) -> Result<Vec<String>, UnitError> {
        for member in self.members_of(name)?.values() {
            if member.instance == name.instance {
                fill_defaults(&mut args, self.lookup(member)?.1);
            }
        }
        Ok(args)
    }

    pub fn set_instance_port(&mut self, unit_key: &str, port: Option<u16>) {
        match port {
            Some(port) => {
                self.instance_ports.insert(unit_key.to_string(), port);
            }
            None => {
                self.instance_ports.remove(unit_key);
            }
        }
    }

    pub fn module(&self, id: &str) -> Option<&ModuleManifest> {
        self.modules.iter().find(|module| module.id == id)
    }

    pub fn module_types_changed_since(&self, before: &Registry) -> BTreeSet<String> {
        let missing_from =
            |other: &Registry, module: &&ModuleManifest| other.module(&module.id).is_none();
        self.modules
            .iter()
            .filter(|module| missing_from(before, module))
            .chain(
                before
                    .modules
                    .iter()
                    .filter(|module| missing_from(self, module)),
            )
            .map(|module| module.module_type.clone())
            .collect()
    }

    pub fn tags(&self, name: &UnitName) -> &[String] {
        self.lookup(name)
            .map_or(&[], |(_, spec)| spec.tags.as_slice())
    }

    pub fn exclusive_claims(&self, name: &UnitName) -> Vec<Claim> {
        let Ok((_, spec)) = self.lookup(name) else {
            return Vec::new();
        };
        let tags = spec
            .tags
            .iter()
            .filter(|tag| self.exclusive_tags.contains(*tag))
            .cloned()
            .map(Claim::Tag);
        let slots = spec.slots.iter().cloned().map(Claim::Slot);
        tags.chain(slots).collect()
    }

    pub fn lookup(&self, name: &UnitName) -> Result<(&ModuleManifest, &UnitSpec), UnitError> {
        let module = self
            .module(&name.module)
            .ok_or_else(|| UnitError::UnknownModule(name.module.clone()))?;
        let spec = module
            .units
            .get(&name.key())
            .ok_or_else(|| UnitError::UnknownUnit {
                module: name.module.clone(),
                key: name.key(),
            })?;
        Ok((module, spec))
    }

    pub fn instantiate(&self, name: &UnitName) -> Result<UnitDef, UnitError> {
        let (module, spec) = self.resolve(name)?;
        let arguments = self.arguments_of(name, spec);
        if !self.probing {
            self.validate_arguments(name, module, spec, &arguments)?;
        }
        let paths = Paths {
            workspace: &self.workspace,
            runtime: &self.runtime,
        };
        let port = self.instance_ports.get(&name.to_string()).copied();
        let mut def = UnitDef::build(name, module, spec, &paths, &arguments, port)?;
        let missing: BTreeSet<UnitName> = def
            .optional
            .iter()
            .filter(|reference| self.lookup(reference).is_err())
            .cloned()
            .collect();
        for relation in [
            &mut def.requires,
            &mut def.wants,
            &mut def.after,
            &mut def.before,
        ] {
            relation.retain(|reference| !missing.contains(reference));
        }
        for reference in def.references() {
            self.resolve(reference).map_err(|source| match source {
                UnitError::UnknownModule(module) if self.absent.contains_key(&module) => {
                    UnitError::Unavailable {
                        unit: name.to_string(),
                        module,
                    }
                }
                source => UnitError::Reference {
                    unit: name.to_string(),
                    reference: reference.to_string(),
                    source: Box::new(source),
                },
            })?;
        }
        if let Some(timer) = &def.timer {
            let (_, target) = self.resolve(&timer.unit)?;
            if target.kind == UnitKind::Timer {
                return Err(UnitError::Invalid {
                    unit: name.to_string(),
                    message: format!("`{}` is a timer: a timer starts no timer", timer.unit),
                });
            }
        }
        Ok(def)
    }

    /// `[resources]` declarations of the whole closure of `name`, keyed by unit, without
    /// expanding `%p` in `exec`/`ready` (the port is what we are about to allocate).
    pub fn resources_of(&self, name: &UnitName) -> Result<BTreeMap<String, Resources>, UnitError> {
        let mut found: BTreeSet<String> = BTreeSet::new();
        let mut queue: VecDeque<UnitName> = VecDeque::from([name.clone()]);
        let mut gathered: BTreeMap<String, Resources> = BTreeMap::new();
        while let Some(name) = queue.pop_front() {
            let key = name.to_string();
            if !found.insert(key.clone()) {
                continue;
            }
            let (module, spec) = self.resolve(&name)?;
            let arguments = self.arguments_of(&name, spec);
            let specifiers = Specifiers {
                instance: name.instance.as_deref(),
                arguments: &arguments,
                port: self.instance_ports.get(&key).copied(),
                name: &key,
                module_dir: &module.dir,
                workspace: &self.workspace,
                runtime: &self.runtime,
            };
            let expand = |text: &String| {
                specifiers
                    .expand(text)
                    .map_err(|source| UnitError::Specifier {
                        unit: key.clone(),
                        source,
                    })
            };
            if let Some(declared) = &spec.resources {
                let mut resources = Resources {
                    tcp_ports: declared.tcp_ports.unwrap_or(0),
                    ..Resources::default()
                };
                for value in &declared.exclusive {
                    let expanded = expand(value)?;
                    if !resources.exclusive.contains(&expanded) {
                        resources.exclusive.push(expanded);
                    }
                }
                gathered.insert(key.clone(), resources);
            }
            for reference in spec
                .requires
                .iter()
                .chain(&spec.wants)
                .chain(&spec.after)
                .chain(&spec.before)
                .chain(&spec.unit)
            {
                let (optional, reference) = relation(reference);
                let reference = UnitName::parse(&expand(&reference.to_string())?)?;
                match self.resolve(&reference) {
                    Err(_) if optional => continue,
                    Err(UnitError::UnknownModule(module)) if self.absent.contains_key(&module) => {
                        return Err(UnitError::Unavailable { unit: key, module });
                    }
                    _ => queue.push_back(reference),
                }
            }
        }
        Ok(gathered)
    }

    pub fn members_of(&self, name: &UnitName) -> Result<BTreeMap<String, UnitName>, UnitError> {
        let mut found: BTreeMap<String, UnitName> = BTreeMap::new();
        let mut queue: VecDeque<UnitName> = VecDeque::from([name.clone()]);
        while let Some(name) = queue.pop_front() {
            let key = name.to_string();
            if found.contains_key(&key) {
                continue;
            }
            let (module, spec) = self.resolve(&name)?;
            found.insert(key.clone(), name.clone());
            let arguments = self.arguments_of(&name, spec);
            let specifiers = Specifiers {
                instance: name.instance.as_deref(),
                arguments: &arguments,
                port: self.instance_ports.get(&key).copied(),
                name: &key,
                module_dir: &module.dir,
                workspace: &self.workspace,
                runtime: &self.runtime,
            };
            for reference in spec.requires.iter().chain(&spec.wants) {
                let (optional, reference) = relation(reference);
                let expanded =
                    specifiers
                        .expand(reference)
                        .map_err(|source| UnitError::Specifier {
                            unit: key.clone(),
                            source,
                        })?;
                let reference = UnitName::parse(&expanded)?;
                match self.resolve(&reference) {
                    Err(_) if optional => continue,
                    Err(UnitError::UnknownModule(module)) if self.absent.contains_key(&module) => {
                        return Err(UnitError::Unavailable { unit: key, module });
                    }
                    Err(error) => return Err(error),
                    Ok(_) => queue.push_back(reference),
                }
            }
        }
        Ok(found)
    }

    pub fn plain_units(&self) -> impl Iterator<Item = UnitName> + '_ {
        self.unit_names().filter(|name| !name.template)
    }

    pub fn unit_names(&self) -> impl Iterator<Item = UnitName> + '_ {
        self.modules.iter().flat_map(|module| {
            module
                .units
                .keys()
                .filter_map(|key| UnitName::from_key(&module.id, key).ok())
        })
    }

    pub fn check(&self) -> Vec<String> {
        let mut problems = [self.unreadable.as_slice(), &self.broken_links].concat();
        for module in &self.modules {
            for (key, spec) in &module.units {
                match UnitName::from_key(&module.id, key) {
                    Ok(name) => {
                        problems.extend(self.check_arguments(&name, module, spec));
                        let concrete = if name.template {
                            name.with_instance(CHECK_INSTANCE)
                        } else {
                            name
                        };
                        if let Err(error) = self.check_unit(&concrete) {
                            problems.push(error);
                        }
                    }
                    Err(error) => problems.push(format!("module `{}`: {error}", module.id)),
                }
            }
        }
        problems
    }

    pub fn unavailable(&self, name: &UnitName) -> Option<String> {
        let probe = name.with_instance(CHECK_INSTANCE);
        let error = closure(std::slice::from_ref(&probe), |unit| {
            self.instantiate_for_check(unit)
        })
        .err()?;
        missing_module(&error)
            .map(|module| format!("needs module `{module}`, which is not installed"))
    }

    fn check_unit(&self, name: &UnitName) -> Result<(), String> {
        // `lucyd check` has no allocated ports: give every checked unit of the
        // check instance a placeholder port so `%p` expands.
        let units = match closure(std::slice::from_ref(name), |unit| {
            self.instantiate_for_check(unit)
        }) {
            Ok(units) => units,
            Err(error) if is_unavailable(&error) => return Ok(()),
            Err(error) => return Err(error.to_string()),
        };
        start_order(&units).map_err(|error| error.to_string())?;
        Ok(())
    }

    fn instantiate_for_check(&self, name: &UnitName) -> Result<UnitDef, UnitError> {
        if name.instance.as_deref() == Some(CHECK_INSTANCE) {
            // A read-only view with a placeholder port and arguments for the check instance:
            // which arguments an instance holds depends on the unit that starts it.
            let mut probe = self.clone();
            probe.probing = true;
            probe.set_instance_args(CHECK_INSTANCE, Some(vec![CHECK_INSTANCE.into(); 9]));
            probe.set_instance_port(&name.to_string(), Some(21000));
            return probe.instantiate(name);
        }
        self.instantiate(name)
    }

    pub(crate) fn resolve(
        &self,
        name: &UnitName,
    ) -> Result<(&ModuleManifest, &UnitSpec), UnitError> {
        if name.is_bare_template() {
            return Err(UnitError::NeedsInstance(name.to_string()));
        }
        self.lookup(name)
            .map_err(|error| match self.lookup(&toggled(name)) {
                Ok(_) if name.template => UnitError::NotATemplate(name.to_string()),
                Ok(_) => UnitError::NeedsInstance(toggled(name).to_string()),
                Err(_) => error,
            })
    }
}

pub fn is_unavailable(error: &UnitError) -> bool {
    missing_module(error).is_some()
}

fn missing_module(error: &UnitError) -> Option<&str> {
    match error {
        UnitError::Unavailable { module, .. } => Some(module),
        UnitError::Reference { source, .. } => missing_module(source),
        _ => None,
    }
}

fn toggled(name: &UnitName) -> UnitName {
    UnitName {
        template: !name.template,
        instance: None,
        ..name.clone()
    }
}
