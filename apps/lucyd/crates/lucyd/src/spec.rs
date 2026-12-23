use std::collections::BTreeMap;

use lucyd_proto::UnitKind;
use serde::Deserialize;

#[derive(Deserialize, Clone, Copy, Debug, Default, PartialEq, Eq)]
#[serde(rename_all = "kebab-case")]
pub enum RestartPolicy {
    #[default]
    No,
    OnFailure,
    Always,
}

/// `ready.tcp`: a fixed port, or a template expanded per instance (e.g. `"%p"`
/// for a port allocated by lucyd).
#[derive(Deserialize, Clone, Debug, PartialEq)]
#[serde(untagged)]
pub enum TcpSpec {
    Port(u16),
    Template(String),
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct ReadySpec {
    pub tcp: Option<TcpSpec>,
    pub exec: Option<Vec<String>>,
    pub timeout: Option<f64>,
}

/// Per-instance resources declared by a template unit. Allocated when the
/// instance starts, released when every unit `@<instance>` is down.
#[derive(Deserialize, Clone, Debug, Default, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct ResourcesSpec {
    /// How many TCP ports lucyd allocates for the instance. The first is `%p`.
    pub tcp_ports: Option<u32>,
    /// Exclusive resource values (e.g. a serial device): two running instances
    /// may not hold the same value.
    #[serde(default)]
    pub exclusive: Vec<String>,
}

/// What a template unit (`robot@`) expects as instance argument (`%a`).
/// The argument is validated against this declaration at `start`, never
/// interpreted: no shell, no path built from it beyond `%a` expansion.
#[derive(Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct ArgSpec {
    pub kind: ArgKind,
    /// With `kind = "module"`, the argument must be the id of an installed module
    /// of this type (e.g. `module_type = "robot"`).
    pub module_type: Option<String>,
}

#[derive(Deserialize, Clone, Copy, Debug, PartialEq, Eq)]
#[serde(rename_all = "kebab-case")]
pub enum ArgKind {
    Module,
    /// The id of a module of the catalog (`installer/modules.json`), installed
    /// or not: what `lucy add` and `lucy remove` take.
    CatalogModule,
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct UnitSpec {
    #[serde(rename = "type")]
    pub kind: UnitKind,
    pub description: Option<String>,
    #[serde(default)]
    pub exec: Vec<String>,
    #[serde(default)]
    pub requires: Vec<String>,
    #[serde(default)]
    pub wants: Vec<String>,
    #[serde(default)]
    pub wanted_by: Vec<String>,
    #[serde(default)]
    pub after: Vec<String>,
    #[serde(default)]
    pub before: Vec<String>,
    #[serde(default)]
    pub env: BTreeMap<String, String>,
    pub cwd: Option<String>,
    #[serde(default)]
    pub restart: RestartPolicy,
    pub restart_sec: Option<f64>,
    /// Whether lucyd relaunches this instance after it crashed (default true).
    /// `false` for a target that drives hardware: the operator starts it again.
    pub relaunch: Option<bool>,
    pub stop_timeout: Option<f64>,
    pub ready: Option<ReadySpec>,
    pub arg: Option<ArgSpec>,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub slots: Vec<String>,
    pub resources: Option<ResourcesSpec>,
    pub unit: Option<String>,
    pub on_active_sec: Option<f64>,
    pub on_unit_active_sec: Option<f64>,
    pub on_unit_inactive_sec: Option<f64>,
}

#[derive(Deserialize, Clone, Debug, Default, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct TagSpec {
    #[serde(default)]
    pub exclusive: bool,
}

impl UnitSpec {
    pub fn arg_module_type(&self) -> Option<String> {
        self.arg
            .as_ref()
            .filter(|arg| arg.kind == ArgKind::Module)
            .and_then(|arg| arg.module_type.clone())
    }
}

#[derive(Deserialize, Debug, Default)]
pub struct ManifestUnits {
    #[serde(default)]
    pub units: BTreeMap<String, UnitSpec>,
    #[serde(default)]
    pub tags: BTreeMap<String, TagSpec>,
}
