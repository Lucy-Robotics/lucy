use serde::{Deserialize, Serialize};

#[derive(Serialize, Deserialize, Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum UnitKind {
    Service,
    Oneshot,
    Target,
    Timer,
}

#[derive(Serialize, Deserialize, Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum ActiveState {
    Inactive,
    Activating,
    Active,
    Deactivating,
    Failed,
}

#[derive(Serialize, Deserialize, Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum JobKind {
    Start,
    Stop,
    Restart,
}

#[derive(Serialize, Deserialize, Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum DaemonPhase {
    Loading,
    Running,
    ShuttingDown,
}

#[derive(Serialize, Deserialize, Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[serde(rename_all = "snake_case")]
pub enum Relation {
    Requires,
    Wants,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct UnitSummary {
    pub name: String,
    pub module: String,
    pub kind: UnitKind,
    pub state: ActiveState,
    pub template: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub instance_of: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub job: Option<JobKind>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub description: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub unavailable: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub tags: Vec<String>,
    /// Arguments a template declares, in order (`%1`, `%2`, ...).
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub args: Vec<ArgInfo>,
}

/// One declared argument of a template.
#[derive(Serialize, Deserialize, Clone, Debug, Default, PartialEq, Eq)]
pub struct ArgInfo {
    pub name: String,
    /// The argument is an installed module of this type.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub module_type: Option<String>,
    /// Installed modules of this type that the template cannot start: they lack a file it needs.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub refused: Vec<String>,
    /// The files an argument of kind `file` may name.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub choices: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub default: Option<String>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct ModuleInfo {
    pub id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub name: Option<String>,
    pub module_type: String,
    pub path: String,
    pub units: Vec<UnitSummary>,
}

#[derive(Serialize, Deserialize, Clone, Debug, Default, PartialEq, Eq)]
pub struct Dependencies {
    pub requires: Vec<String>,
    pub wants: Vec<String>,
    pub after: Vec<String>,
    pub before: Vec<String>,
    pub required_by: Vec<String>,
    pub wanted_by: Vec<String>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct TimerDetail {
    pub unit: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub on_active_ms: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub on_unit_active_ms: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub on_unit_inactive_ms: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub next_unix_ms: Option<u64>,
}

impl TimerDetail {
    /// Label and value of each line a client shows for the timer.
    pub fn fields(&self, now_ms: u64) -> Vec<(&'static str, String)> {
        let seconds = |ms: u64| format!("{}s", ms as f64 / 1000.0);
        let mut fields = vec![("starts", self.unit.clone())];
        for (label, ms) in [
            ("on active", self.on_active_ms),
            ("on unit active", self.on_unit_active_ms),
            ("on unit inactive", self.on_unit_inactive_ms),
        ] {
            fields.extend(ms.map(|ms| (label, seconds(ms))));
        }
        fields.extend(
            self.next_unix_ms
                .map(|at| ("next in", seconds(at.saturating_sub(now_ms)))),
        );
        fields
    }
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct UnitDetail {
    pub summary: UnitSummary,
    pub exec: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub cwd: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pid: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub since_unix_ms: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub exit_code: Option<i32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub reason: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub timer: Option<TimerDetail>,
    pub dependencies: Dependencies,
    pub logs: Vec<String>,
}

/// installer/progress.py writes it before what it reports to the control panel.
const REPORT_PREFIX: &str = "progress: ";

impl UnitDetail {
    /// The log for a person: without the reports for the control panel.
    pub fn printed(&self) -> Vec<&str> {
        self.logs
            .iter()
            .map(String::as_str)
            .filter(|line| !line.starts_with(REPORT_PREFIX))
            .collect()
    }
}

/// One allocated tcp port of an instance: `unit` is the declaring unit
/// (`core.api@<instance>`), `port` its `%p`.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct InstancePort {
    pub unit: String,
    pub port: u16,
}

/// A running instance: name, arguments (`%1`, `%2`, ...), allocated ports.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct InstanceInfo {
    pub instance: String,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub args: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub ports: Vec<InstancePort>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct DepNode {
    pub name: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub relation: Option<Relation>,
    pub state: ActiveState,
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub repeated: bool,
    pub children: Vec<DepNode>,
}
