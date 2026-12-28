use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};
use std::time::Duration;

use lucyd_proto::UnitKind;
use thiserror::Error;

use crate::manifest::ModuleManifest;
use crate::name::{NameError, UnitName};
use crate::spec::{ReadySpec, RestartPolicy, TcpSpec, UnitSpec};

/// Resources a unit asks lucyd to allocate for its instance (from `[resources]`).
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Resources {
    pub tcp_ports: u32,
    pub exclusive: Vec<String>,
}

pub const OPTIONAL_MARK: char = '?';

pub fn relation(text: &str) -> (bool, &str) {
    match text.strip_prefix(OPTIONAL_MARK) {
        Some(rest) => (true, rest),
        None => (false, text),
    }
}

/// The argument (`1` to `9`) a reference uses outside `<...>@%i`.
fn shares_units_across_instances(text: &str) -> Option<char> {
    let (_, reference) = relation(text);
    if reference.ends_with("@%i") {
        return None;
    }
    argument_digits(reference).next()
}

/// The arguments `text` uses: `1` and `2` for `%1+%2`.
pub fn argument_digits(text: &str) -> impl Iterator<Item = char> + '_ {
    let mut chars = text.chars();
    std::iter::from_fn(move || loop {
        if chars.next()? == '%' {
            if let Some(digit @ '1'..='9') = chars.next() {
                return Some(digit);
            }
        }
    })
}
use crate::specifier::{SpecifierError, Specifiers};

const DEFAULT_STOP_TIMEOUT: f64 = 10.0;
const DEFAULT_RESTART_SEC: f64 = 1.0;
const DEFAULT_READY_TIMEOUT: f64 = 30.0;
const MIN_REPEAT_SEC: f64 = 0.1;
const MAX_TIMER_SEC: f64 = 31_536_000.0;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Probe {
    Tcp(u16),
    Exec(Vec<String>),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Readiness {
    pub probe: Probe,
    pub timeout: Duration,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct TimerDef {
    pub unit: UnitName,
    pub on_active: Option<Duration>,
    pub on_unit_active: Option<Duration>,
    pub on_unit_inactive: Option<Duration>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct UnitDef {
    pub name: UnitName,
    pub kind: UnitKind,
    pub description: Option<String>,
    pub exec: Vec<String>,
    pub env: BTreeMap<String, String>,
    pub cwd: PathBuf,
    pub requires: Vec<UnitName>,
    pub wants: Vec<UnitName>,
    pub after: Vec<UnitName>,
    pub before: Vec<UnitName>,
    pub optional: BTreeSet<UnitName>,
    pub restart: RestartPolicy,
    pub restart_sec: Duration,
    pub relaunch: bool,
    pub stop_timeout: Duration,
    pub ready: Option<Readiness>,
    pub timer: Option<TimerDef>,
    pub resources: Resources,
}

#[derive(Debug, Error, PartialEq, Eq)]
pub enum UnitError {
    #[error(transparent)]
    Name(#[from] NameError),
    #[error("no module `{0}` is installed")]
    UnknownModule(String),
    #[error("module `{module}` declares no unit `{key}`")]
    UnknownUnit { module: String, key: String },
    #[error("`{0}` is a template: give an instance, as in `{0}<robot>`")]
    NeedsInstance(String),
    #[error("`{0}` is not a template and takes no instance")]
    NotATemplate(String),
    #[error("{unit}: {source}")]
    Specifier {
        unit: String,
        source: SpecifierError,
    },
    #[error("{unit}: {message}")]
    Invalid { unit: String, message: String },
    #[error("{unit} needs module `{module}`, which is not installed")]
    Unavailable { unit: String, module: String },
    #[error("{unit} refers to {reference}: {source}")]
    Reference {
        unit: String,
        reference: String,
        source: Box<UnitError>,
    },
}

pub struct Paths<'a> {
    pub workspace: &'a Path,
    pub runtime: &'a Path,
}

impl UnitDef {
    pub fn build(
        name: &UnitName,
        module: &ModuleManifest,
        spec: &UnitSpec,
        paths: &Paths<'_>,
        arguments: &[String],
        port: Option<u16>,
    ) -> Result<UnitDef, UnitError> {
        let display = name.to_string();
        let specifiers = Specifiers {
            instance: name.instance.as_deref(),
            arguments,
            port,
            name: &display,
            module_dir: &module.dir,
            workspace: paths.workspace,
            runtime: paths.runtime,
        };
        let expand = |text: &str| {
            specifiers
                .expand(text)
                .map_err(|source| UnitError::Specifier {
                    unit: display.clone(),
                    source,
                })
        };
        let expand_all = |items: &[String]| {
            items
                .iter()
                .map(|item| expand(item))
                .collect::<Result<Vec<_>, _>>()
        };
        let optional = std::cell::RefCell::new(BTreeSet::new());
        let names = |items: &[String]| -> Result<Vec<UnitName>, UnitError> {
            items
                .iter()
                .map(|item| {
                    let (is_optional, reference) = relation(item);
                    let name = UnitName::parse(&expand(reference)?)?;
                    if is_optional {
                        optional.borrow_mut().insert(name.clone());
                    }
                    Ok(name)
                })
                .collect()
        };
        let invalid = |message: &str| UnitError::Invalid {
            unit: display.clone(),
            message: message.to_string(),
        };

        // `%1` in a relation would make two instances of the template share units.
        for (field, values) in [
            ("requires", &spec.requires),
            ("wants", &spec.wants),
            ("after", &spec.after),
            ("before", &spec.before),
            ("unit", &spec.unit.iter().cloned().collect::<Vec<_>>()),
        ] {
            if let Some(digit) = values
                .iter()
                .find_map(|value| shares_units_across_instances(value))
            {
                return Err(invalid(&format!(
                    "`%{digit}` is not allowed in `{field}` outside a `<...>@%i` reference: only `%i` may vary per instance"
                )));
            }
        }

        let exec = expand_all(&spec.exec)?;
        match (spec.kind, exec.is_empty()) {
            (UnitKind::Target, false) => return Err(invalid("a target runs no `exec`")),
            (UnitKind::Timer, false) => return Err(invalid("a timer runs no `exec`")),
            (UnitKind::Service | UnitKind::Oneshot, true) => {
                return Err(invalid("`exec` is empty"))
            }
            _ => {}
        }
        let env = spec
            .env
            .iter()
            .map(|(key, value)| Ok((key.clone(), expand(value)?)))
            .collect::<Result<_, UnitError>>()?;
        let cwd = match &spec.cwd {
            Some(cwd) => PathBuf::from(expand(cwd)?),
            None => module.dir.clone(),
        };
        let requires = names(&spec.requires)?;
        let wants = names(&spec.wants)?;
        let mut after = names(&spec.after)?;
        if spec.kind == UnitKind::Target {
            after.extend(requires.iter().chain(&wants).cloned());
        }
        let ready = spec
            .ready
            .as_ref()
            .map(|ready| readiness(ready, &expand).map_err(|message| invalid(&message)))
            .transpose()?;
        let resources = match (&spec.resources, name.instance.is_some()) {
            (Some(resources), true) if resources.tcp_ports.unwrap_or(0) > 1 => {
                return Err(invalid(
                    "`resources.tcp_ports` allows at most 1 port per unit (`%p` is a single port)",
                ));
            }
            (Some(resources), true) => Resources {
                tcp_ports: resources.tcp_ports.unwrap_or(0),
                exclusive: expand_all(&resources.exclusive)?,
            },
            (Some(_), false) => {
                return Err(invalid(
                    "`resources` are only for template units with an instance",
                ))
            }
            (None, _) => Resources::default(),
        };
        let before = names(&spec.before)?;
        let timer = timer(spec, &names, &display)?;
        Ok(UnitDef {
            name: name.clone(),
            kind: spec.kind,
            description: spec.description.clone(),
            exec,
            env,
            cwd,
            requires,
            wants,
            after,
            before,
            optional: optional.take(),
            restart: spec.restart,
            restart_sec: seconds(spec.restart_sec, DEFAULT_RESTART_SEC),
            relaunch: spec.relaunch.unwrap_or(true),
            stop_timeout: seconds(spec.stop_timeout, DEFAULT_STOP_TIMEOUT),
            ready,
            timer,
            resources,
        })
    }

    pub fn members(&self) -> impl Iterator<Item = &UnitName> {
        self.requires.iter().chain(&self.wants)
    }

    pub fn retain_members(&mut self, keep: impl Fn(&UnitName) -> bool) {
        self.requires.retain(&keep);
        self.wants.retain(&keep);
    }

    pub fn references(&self) -> impl Iterator<Item = &UnitName> {
        self.members()
            .chain(&self.after)
            .chain(&self.before)
            .chain(self.timer.iter().map(|timer| &timer.unit))
    }
}

type Names<'a> = dyn Fn(&[String]) -> Result<Vec<UnitName>, UnitError> + 'a;

fn timer(spec: &UnitSpec, names: &Names, unit: &str) -> Result<Option<TimerDef>, UnitError> {
    let invalid = |message: String| UnitError::Invalid {
        unit: unit.to_string(),
        message,
    };
    let given = [
        ("unit", spec.unit.is_some()),
        ("on_active_sec", spec.on_active_sec.is_some()),
        ("on_unit_active_sec", spec.on_unit_active_sec.is_some()),
        ("on_unit_inactive_sec", spec.on_unit_inactive_sec.is_some()),
    ];
    if spec.kind != UnitKind::Timer {
        return match given.iter().find(|(_, set)| *set) {
            Some((key, _)) => Err(invalid(format!("`{key}` is only for a timer"))),
            None => Ok(None),
        };
    }
    let target = spec
        .unit
        .as_ref()
        .ok_or_else(|| invalid("a timer needs `unit`, the unit it starts".into()))?;
    let target = names(std::slice::from_ref(target))?.remove(0);
    if target.to_string() == unit {
        return Err(invalid("a timer cannot start itself".into()));
    }
    let interval = |key: &str, value: Option<f64>, min: f64| match value {
        None => Ok(None),
        Some(secs) if secs.is_finite() && secs >= min && secs <= MAX_TIMER_SEC => {
            Ok(Some(Duration::from_secs_f64(secs)))
        }
        Some(secs) => Err(invalid(format!(
            "`{key}` is {secs}: expected a number of seconds from {min} to {MAX_TIMER_SEC}"
        ))),
    };
    let timer = TimerDef {
        unit: target,
        on_active: interval("on_active_sec", spec.on_active_sec, 0.0)?,
        on_unit_active: interval(
            "on_unit_active_sec",
            spec.on_unit_active_sec,
            MIN_REPEAT_SEC,
        )?,
        on_unit_inactive: interval(
            "on_unit_inactive_sec",
            spec.on_unit_inactive_sec,
            MIN_REPEAT_SEC,
        )?,
    };
    if timer.on_active.is_none()
        && timer.on_unit_active.is_none()
        && timer.on_unit_inactive.is_none()
    {
        return Err(invalid(
            "a timer needs `on_active_sec`, `on_unit_active_sec` or `on_unit_inactive_sec`".into(),
        ));
    }
    Ok(Some(timer))
}

type Expander<'a> = dyn Fn(&str) -> Result<String, UnitError> + 'a;

fn readiness(ready: &ReadySpec, expand: &Expander) -> Result<Readiness, String> {
    let probe = match (&ready.tcp, &ready.exec) {
        (Some(TcpSpec::Port(port)), None) => Probe::Tcp(*port),
        (Some(TcpSpec::Template(template)), None) => {
            let text = expand(template).map_err(|error| error.to_string())?;
            let port: u16 = text.trim().parse().map_err(|_| {
                format!("`ready.tcp` template `{template}` expanded to `{text}`, not a port")
            })?;
            Probe::Tcp(port)
        }
        (None, Some(exec)) if !exec.is_empty() => Probe::Exec(
            exec.iter()
                .map(|item| expand(item).map_err(|error| error.to_string()))
                .collect::<Result<Vec<_>, _>>()?,
        ),
        _ => return Err("`ready` takes exactly one of `tcp` or a non-empty `exec`".into()),
    };
    Ok(Readiness {
        probe,
        timeout: seconds(ready.timeout, DEFAULT_READY_TIMEOUT),
    })
}

fn seconds(value: Option<f64>, default: f64) -> Duration {
    Duration::from_secs_f64(
        value
            .filter(|v| v.is_finite() && *v >= 0.0)
            .unwrap_or(default),
    )
}
