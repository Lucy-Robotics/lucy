use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

/// One unit of an instance, as recorded in the runtime snapshot.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct SnapshotUnit {
    pub name: String,
    /// Process group id when the unit runs a process (pgid == pid on unix).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pid: Option<u32>,
}

/// Runtime snapshot of one instance: argument, allocated resources, running units.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct InstanceSnapshot {
    pub instance: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub arg: Option<String>,
    /// unit key (`module.unit@instance`) → allocated tcp port.
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub port_of: BTreeMap<String, u16>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub exclusive: Vec<String>,
    pub units: Vec<SnapshotUnit>,
}

pub fn snapshot_file(runtime: &Path) -> PathBuf {
    runtime.join("instances.json")
}

pub fn write(runtime: &Path, instances: &[InstanceSnapshot]) -> std::io::Result<()> {
    fs::create_dir_all(runtime)?;
    let tmp = snapshot_file(runtime).with_extension("json.tmp");
    fs::write(&tmp, serde_json::to_string_pretty(instances)?)?;
    fs::rename(tmp, snapshot_file(runtime))
}

pub fn read(runtime: &Path) -> Vec<InstanceSnapshot> {
    fs::read_to_string(snapshot_file(runtime))
        .ok()
        .and_then(|text| serde_json::from_str(&text).ok())
        .unwrap_or_default()
}

/// A clean shutdown leaves nothing to restore.
pub fn clear(runtime: &Path) {
    let _ = fs::remove_file(snapshot_file(runtime));
}

/// Reap the recorded process groups of a crashed daemon before relaunching.
pub fn kill_leftovers(instances: &[InstanceSnapshot]) {
    for instance in instances {
        for unit in &instance.units {
            if let Some(pid) = unit.pid {
                crate::process::kill_group(pid);
            }
        }
    }
}
