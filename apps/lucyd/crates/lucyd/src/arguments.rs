//! Arguments of an instance (`%1` to `%9`): what a start resolves to, and what a
//! template may declare.

use std::path::{Path, PathBuf};

use lucyd_proto::ArgInfo;

use crate::manifest::ModuleManifest;
use crate::name::UnitName;
use crate::registry::Registry;
use crate::spec::{ArgKind, ArgSpec, UnitSpec};
use crate::specifier::Specifiers;
use crate::unit::{argument_digits, UnitError};

const MAX_ARGS: usize = 9;

/// Appends the defaults `spec` declares after `args`, up to the first argument without one.
pub fn fill_defaults(args: &mut Vec<String>, spec: &UnitSpec) {
    let defaults = spec.args.iter().skip(args.len());
    args.extend(defaults.map_while(|decl| decl.default.clone()));
}

fn invalid(unit: &UnitName, message: String) -> UnitError {
    UnitError::Invalid {
        unit: unit.to_string(),
        message,
    }
}

fn missing(unit: &UnitName, spec: &UnitSpec, index: usize) -> UnitError {
    let number = index + 1;
    match spec.args.get(index) {
        Some(decl) => invalid(
            unit,
            format!("argument `{}` (`%{number}`) is missing", decl.name),
        ),
        None => invalid(unit, format!("argument `%{number}` is missing")),
    }
}

impl Registry {
    /// The unit a start runs and the arguments of its instance. Each argument is the given
    /// one, else the one recorded for the instance, else its default.
    pub fn resolve_start(
        &self,
        name: &UnitName,
        mut given: Vec<String>,
    ) -> Result<(UnitName, Vec<String>), UnitError> {
        if !name.template {
            return if given.is_empty() {
                Ok((name.clone(), given))
            } else {
                Err(invalid(name, "not a template, it takes no argument".into()))
            };
        }
        let concrete = match name.instance {
            Some(_) => name.clone(),
            None => name.with_instance("any"),
        };
        let (module, spec) = self.resolve(&concrete)?;
        // A template that declares nothing still takes one free `%1`.
        let most = spec.args.len().max(1);
        if given.len() > most {
            let count = given.len();
            return Err(invalid(
                name,
                format!("takes at most {most} argument(s), got {count}"),
            ));
        }
        if let Some(index) = given.iter().position(String::is_empty) {
            return Err(missing(name, spec, index));
        }

        let declares = !spec.args.is_empty();
        let known = |instance: &str| self.instance_args(instance).is_some();
        let name = match &name.instance {
            Some(typed) if given.is_empty() && declares && !known(typed) => {
                given.push(typed.clone());
                self.named_by_arguments(name, spec, &given)?
            }
            Some(_) => name.clone(),
            None if given.is_empty() && !declares => {
                return Err(UnitError::NeedsInstance(name.to_string()))
            }
            None => self.named_by_arguments(name, spec, &given)?,
        };
        let instance = name.instance.as_deref().unwrap_or_default();

        let mut args = self.instance_args(instance).unwrap_or_default().to_vec();
        for (index, value) in given.into_iter().enumerate() {
            match args.get(index) {
                Some(recorded) if *recorded != value => {
                    return Err(invalid(
                        &name,
                        format!(
                            "instance `{instance}` is already running with argument `{recorded}`"
                        ),
                    ))
                }
                Some(_) => {}
                None => args.push(value),
            }
        }
        if args.is_empty() && declares {
            args.push(instance.to_string());
        }
        fill_defaults(&mut args, spec);
        if args.len() < spec.args.len() {
            return Err(missing(&name, spec, args.len()));
        }
        self.validate_arguments(&name, module, spec, &args)?;
        Ok((name, args))
    }

    fn named_by_arguments(
        &self,
        name: &UnitName,
        spec: &UnitSpec,
        given: &[String],
    ) -> Result<UnitName, UnitError> {
        let mut instance = spec.instance_pattern().to_string();
        for digit in argument_digits(spec.instance_pattern()) {
            let index = digit as usize - '1' as usize;
            let default = || spec.args.get(index).and_then(|decl| decl.default.as_ref());
            let value = given
                .get(index)
                .or_else(default)
                .ok_or_else(|| missing(name, spec, index))?;
            instance = instance.replace(&format!("%{digit}"), value);
        }
        Ok(UnitName::parse(&format!(
            "{}{instance}",
            name.template_name()
        ))?)
    }

    /// Validates the arguments `spec` declares; an instance may hold more than one unit needs.
    pub(crate) fn validate_arguments(
        &self,
        unit: &UnitName,
        module: &ModuleManifest,
        spec: &UnitSpec,
        args: &[String],
    ) -> Result<(), UnitError> {
        spec.args
            .iter()
            .zip(args)
            .try_for_each(|(decl, value)| self.validate_argument(module, decl, value))
            .map_err(|message| invalid(unit, message))
    }

    /// The value is matched against a list, never interpreted.
    fn validate_argument(
        &self,
        module: &ModuleManifest,
        decl: &ArgSpec,
        value: &str,
    ) -> Result<(), String> {
        match decl.kind {
            ArgKind::Module => {
                let found = self
                    .module(value)
                    .ok_or_else(|| format!("argument `{value}` is not an installed module"))?;
                match &decl.module_type {
                    Some(expected) if *expected != found.module_type => Err(format!(
                        "argument `{value}` is module `{}` of type `{}`, expected type `{expected}`",
                        found.id, found.module_type
                    )),
                    _ => match missing_file(found, decl) {
                        Some(file) => Err(format!(
                            "argument `{value}` is module `{}`, which has no `{file}`",
                            found.id
                        )),
                        None => Ok(()),
                    },
                }
            }
            ArgKind::CatalogModule => {
                let unknown = value
                    .split('+')
                    .map(|id| id.strip_prefix('-').unwrap_or(id))
                    .find(|id| self.module(id).is_none() && !self.absent.contains_key(*id));
                match unknown {
                    Some(id) => Err(format!("argument `{id}` is not a module of the catalog")),
                    None => Ok(()),
                }
            }
            ArgKind::File => {
                let choices = self.choices(module, decl);
                if choices.iter().any(|choice| choice == value) {
                    Ok(())
                } else {
                    Err(format!(
                        "argument `{value}` is not a known {} (known: {})",
                        decl.name,
                        choices.join(", ")
                    ))
                }
            }
        }
    }

    pub fn argument_infos(&self, module: &ModuleManifest, spec: &UnitSpec) -> Vec<ArgInfo> {
        spec.args
            .iter()
            .map(|decl| ArgInfo {
                name: decl.name.clone(),
                module_type: match decl.kind {
                    ArgKind::Module => decl.module_type.clone(),
                    ArgKind::CatalogModule | ArgKind::File => None,
                },
                refused: self.refused(decl),
                choices: self.choices(module, decl),
                default: decl.default.clone(),
            })
            .collect()
    }

    fn refused(&self, decl: &ArgSpec) -> Vec<String> {
        self.modules
            .iter()
            .filter(|module| decl.module_type.as_ref() == Some(&module.module_type))
            .filter(|module| missing_file(module, decl).is_some())
            .map(|module| module.id.clone())
            .collect()
    }

    /// Names, without extension, of the files an argument of kind `file` may take.
    fn choices(&self, module: &ModuleManifest, decl: &ArgSpec) -> Vec<String> {
        let (ArgKind::File, Some(extension)) = (decl.kind, &decl.extension) else {
            return vec![];
        };
        let Ok(dir) = self.files_dir(module, decl) else {
            return vec![];
        };
        let suffix = format!(".{extension}");
        let mut names: Vec<String> = std::fs::read_dir(dir)
            .into_iter()
            .flatten()
            .flatten()
            .filter(|entry| entry.path().is_file())
            .filter_map(|entry| {
                let file = entry.file_name().into_string().ok()?;
                let name = file.strip_suffix(&suffix)?;
                (!name.is_empty()).then(|| name.to_string())
            })
            .collect();
        names.sort();
        names
    }

    fn files_dir(&self, module: &ModuleManifest, decl: &ArgSpec) -> Result<PathBuf, String> {
        let dir = decl.dir.as_deref().unwrap_or_default();
        let specifiers = Specifiers {
            instance: None,
            arguments: &[],
            port: None,
            name: "",
            module_dir: &module.dir,
            workspace: &self.workspace,
            runtime: &self.runtime,
        };
        specifiers
            .expand(dir)
            .map(PathBuf::from)
            .map_err(|error| error.to_string())
    }

    fn is_in_absent_module(&self, path: &Path) -> bool {
        self.absent
            .values()
            .flatten()
            .any(|dir| path.starts_with(dir))
    }

    /// What `lucyd check` reports about the arguments a unit declares.
    pub(crate) fn check_arguments(
        &self,
        name: &UnitName,
        module: &ModuleManifest,
        spec: &UnitSpec,
    ) -> Vec<String> {
        let mut problems = vec![];
        if !name.template && (!spec.args.is_empty() || spec.instance.is_some()) {
            problems.push("`args` and `instance` are only for template units".to_string());
        }
        if spec.args.len() > MAX_ARGS {
            problems.push(format!("at most {MAX_ARGS} `args` (`%1` to `%9`)"));
        }
        problems.extend(instance_problem(name, spec));
        for (index, decl) in spec.args.iter().enumerate() {
            let label = &decl.name;
            if spec.args[..index].iter().any(|other| other.name == *label) {
                problems.push(format!("argument `{label}` is declared twice"));
            }
            match self.declaration_problem(module, decl) {
                Some(problem) => problems.push(format!("argument `{label}`: {problem}")),
                None => problems.extend(self.default_problem(module, decl)),
            }
        }
        problems
            .into_iter()
            .map(|problem| format!("{name}: {problem}"))
            .collect()
    }

    fn declaration_problem(&self, module: &ModuleManifest, decl: &ArgSpec) -> Option<String> {
        match decl.kind {
            ArgKind::Module if decl.module_type.is_none() => {
                Some("kind `module` needs `module_type`".into())
            }
            ArgKind::File if decl.dir.is_none() || decl.extension.is_none() => {
                Some("kind `file` needs `dir` and `extension`".into())
            }
            ArgKind::File => match self.files_dir(module, decl) {
                Err(error) => Some(error),
                Ok(dir) if !dir.is_dir() && !self.is_in_absent_module(&dir) => {
                    Some(format!("no folder `{}`", dir.display()))
                }
                Ok(_) => None,
            },
            _ => None,
        }
    }

    fn default_problem(&self, module: &ModuleManifest, decl: &ArgSpec) -> Option<String> {
        let default = decl.default.as_deref()?;
        let error = self.validate_argument(module, decl, default).err()?;
        let not_installed = match decl.kind {
            ArgKind::Module => self.absent.contains_key(default),
            ArgKind::File => self
                .files_dir(module, decl)
                .is_ok_and(|dir| self.is_in_absent_module(&dir)),
            ArgKind::CatalogModule => false,
        };
        (!not_installed).then(|| format!("default of `{}`: {error}", decl.name))
    }
}

fn missing_file<'a>(module: &ModuleManifest, decl: &'a ArgSpec) -> Option<&'a String> {
    let mut files = decl.module_files.iter();
    files.find(|file| !module.dir.join(file).is_file())
}

fn instance_problem(name: &UnitName, spec: &UnitSpec) -> Option<String> {
    let Some(pattern) = &spec.instance else {
        return (spec.args.len() > 1)
            .then(|| "several `args` need `instance`, e.g. `instance = \"%1\"`".into());
    };
    let mut example = pattern.clone();
    for digit in argument_digits(pattern) {
        if digit as usize - '0' as usize > spec.args.len() {
            return Some(format!("`instance` uses `%{digit}`, which is not declared"));
        }
        example = example.replace(&format!("%{digit}"), "x");
    }
    if example == *pattern {
        return Some("`instance` uses no argument: every start would share one instance".into());
    }
    UnitName::parse(&format!("{}{example}", name.template_name()))
        .err()
        .map(|error| format!("`instance`: {error}"))
}
