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

#[derive(Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct ReadySpec {
    pub tcp: Option<u16>,
    pub exec: Option<Vec<String>>,
    pub timeout: Option<f64>,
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
    pub after: Vec<String>,
    #[serde(default)]
    pub before: Vec<String>,
    #[serde(default)]
    pub env: BTreeMap<String, String>,
    pub cwd: Option<String>,
    #[serde(default)]
    pub restart: RestartPolicy,
    pub restart_sec: Option<f64>,
    pub stop_timeout: Option<f64>,
    pub ready: Option<ReadySpec>,
    pub unit: Option<String>,
    pub on_active_sec: Option<f64>,
    pub on_unit_active_sec: Option<f64>,
    pub on_unit_inactive_sec: Option<f64>,
}

#[derive(Deserialize, Debug, Default)]
pub struct ManifestUnits {
    #[serde(default)]
    pub units: BTreeMap<String, UnitSpec>,
}
