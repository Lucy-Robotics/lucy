use std::path::{Path, PathBuf};

use lucyd_proto::address::runtime_dir;
use lucyd_proto::UnitKind;

use crate::graph::{closure, start_order};
use crate::manifest::{load_modules, ManifestError, ModuleManifest};
use crate::name::UnitName;
use crate::spec::UnitSpec;
use crate::unit::{Paths, UnitDef, UnitError};

const CHECK_INSTANCE: &str = "check";

#[derive(Debug, Clone)]
pub struct Registry {
    pub workspace: PathBuf,
    pub runtime: PathBuf,
    pub modules: Vec<ModuleManifest>,
}

impl Registry {
    pub fn load(workspace: &Path) -> Result<Registry, ManifestError> {
        Ok(Registry::new(workspace, load_modules(workspace)?))
    }

    pub fn new(workspace: &Path, modules: Vec<ModuleManifest>) -> Registry {
        Registry {
            workspace: workspace.to_path_buf(),
            runtime: runtime_dir(workspace),
            modules,
        }
    }

    pub fn module(&self, id: &str) -> Option<&ModuleManifest> {
        self.modules.iter().find(|module| module.id == id)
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
        let paths = Paths {
            workspace: &self.workspace,
            runtime: &self.runtime,
        };
        let def = UnitDef::build(name, module, spec, &paths)?;
        for reference in def.references() {
            self.resolve(reference)
                .map_err(|source| UnitError::Reference {
                    unit: name.to_string(),
                    reference: reference.to_string(),
                    source: Box::new(source),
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
        let mut problems = Vec::new();
        for module in &self.modules {
            for key in module.units.keys() {
                match UnitName::from_key(&module.id, key) {
                    Ok(name) => {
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

    fn check_unit(&self, name: &UnitName) -> Result<(), String> {
        let units = closure(std::slice::from_ref(name), |unit| self.instantiate(unit))
            .map_err(|error| error.to_string())?;
        start_order(&units).map_err(|error| error.to_string())?;
        Ok(())
    }

    fn resolve(&self, name: &UnitName) -> Result<(&ModuleManifest, &UnitSpec), UnitError> {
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

fn toggled(name: &UnitName) -> UnitName {
    UnitName {
        template: !name.template,
        instance: None,
        ..name.clone()
    }
}
