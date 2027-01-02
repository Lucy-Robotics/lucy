use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};

/// One unit of an instance, as recorded in the runtime snapshot.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct SnapshotUnit {
    pub name: String,
    /// Process group id when the unit runs a process (pgid == pid on unix).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pid: Option<u32>,
    /// Start time of `pid` (clock ticks since boot on Linux, `ps` lstart text elsewhere),
    /// so a reused pid is never mistaken for one of ours.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub started: Option<String>,
}

/// Runtime snapshot of one instance: arguments, allocated resources, running units.
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct InstanceSnapshot {
    pub instance: String,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub args: Vec<String>,
    /// The only argument, as written by a lucyd older than protocol 2: read into `args`.
    #[serde(default, skip_serializing)]
    pub arg: Option<String>,
    /// unit key (`module.unit@instance`) → allocated tcp port.
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub port_of: BTreeMap<String, u16>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub exclusive: Vec<String>,
    /// Identifier of the boot that wrote the snapshot: after a reboot every pid is stale.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub boot_id: Option<String>,
    /// False when a unit of the instance opts out (`relaunch = false`): leftovers are
    /// reaped but the instance is left stopped.
    #[serde(default = "yes")]
    pub relaunch: bool,
    pub units: Vec<SnapshotUnit>,
}

fn yes() -> bool {
    true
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

pub fn read(runtime: &Path) -> Result<Vec<InstanceSnapshot>> {
    let path = snapshot_file(runtime);
    let content = match fs::read(&path) {
        Ok(content) => content,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(error).with_context(|| format!("cannot read {}", path.display())),
    };
    let mut instances: Vec<InstanceSnapshot> = match serde_json::from_slice(&content) {
        Ok(instances) => instances,
        Err(error) => {
            set_aside(&path, &error)?;
            return Ok(Vec::new());
        }
    };
    for instance in &mut instances {
        if instance.args.is_empty() {
            instance.args.extend(instance.arg.take());
        }
    }
    Ok(instances)
}

fn set_aside(path: &Path, error: &serde_json::Error) -> Result<()> {
    let kept = path.with_extension("json.invalid");
    fs::rename(path, &kept).with_context(|| {
        format!(
            "cannot set the invalid snapshot {} aside ({error})",
            path.display()
        )
    })?;
    tracing::error!(
        "invalid snapshot kept as {}: {error}; nothing is relaunched, units of the previous lucyd may still run",
        kept.display()
    );
    Ok(())
}

/// A clean shutdown leaves nothing to restore.
pub fn clear(runtime: &Path) {
    let _ = fs::remove_file(snapshot_file(runtime));
}

/// Identifier of the current boot; on Windows, of the logon session, which a reboot ends.
pub fn boot_id() -> Option<String> {
    #[cfg(target_os = "linux")]
    {
        std::fs::read_to_string("/proc/sys/kernel/random/boot_id")
            .ok()
            .map(|text| text.trim().to_string())
    }
    #[cfg(all(unix, not(target_os = "linux")))]
    {
        command_output("sysctl", &["-n", "kern.boottime"])
    }
    #[cfg(windows)]
    {
        super::windows_session::logon_id()
    }
}

/// Start time of a process, as an opaque string compared for equality.
pub fn start_time(pid: u32) -> Option<String> {
    #[cfg(target_os = "linux")]
    {
        let stat = std::fs::read_to_string(format!("/proc/{pid}/stat")).ok()?;
        // Field 2 (comm) may contain spaces and parentheses: split after the last `)`.
        let after = stat.rsplit_once(')')?.1;
        // `after` starts at field 3, so field 22 is index 19.
        after.split_whitespace().nth(19).map(str::to_string)
    }
    #[cfg(all(unix, not(target_os = "linux")))]
    {
        command_output("ps", &["-o", "lstart=", "-p", &pid.to_string()])
    }
    #[cfg(not(unix))]
    {
        let _ = pid;
        None
    }
}

#[cfg(all(unix, not(target_os = "linux")))]
fn command_output(program: &str, args: &[&str]) -> Option<String> {
    let output = std::process::Command::new(program)
        .args(args)
        .output()
        .ok()?;
    let text = String::from_utf8(output.stdout).ok()?.trim().to_string();
    (output.status.success() && !text.is_empty()).then_some(text)
}

/// Whether `pid` is still the group leader we recorded (same start time, own group).
#[cfg(unix)]
fn is_ours(unit: &SnapshotUnit, pid: u32) -> bool {
    let Some(started) = &unit.started else {
        return false;
    };
    start_time(pid).as_ref() == Some(started)
        && unsafe { libc::getpgid(pid as libc::pid_t) } == pid as libc::pid_t
}

/// Reap the recorded process groups of a crashed daemon before relaunching.
/// Returns false (and kills nothing) when the snapshot comes from another boot.
/// Waits, bounded, for the killed groups to disappear so their ports are free.
pub fn kill_leftovers(instances: &[InstanceSnapshot]) -> bool {
    let current = boot_id();
    let same_boot = instances
        .iter()
        .all(|instance| instance.boot_id.is_none() || instance.boot_id == current);
    #[cfg(unix)]
    if same_boot {
        reap_groups(instances);
    }
    same_boot
}

#[cfg(unix)]
fn reap_groups(instances: &[InstanceSnapshot]) {
    use crate::port_claim::port_free;
    let mut killed: Vec<u32> = Vec::new();
    for instance in instances {
        for unit in &instance.units {
            if let Some(pid) = unit.pid.filter(|pid| is_ours(unit, *pid)) {
                crate::process::kill_group(pid);
                killed.push(pid);
            }
        }
    }
    let is_any_running = || {
        killed
            .iter()
            .any(|pid| unsafe { libc::killpg(*pid as libc::pid_t, 0) } == 0)
    };
    let is_any_port_taken = || {
        let mut ports = instances.iter().flat_map(|entry| entry.port_of.values());
        ports.any(|port| !port_free(*port))
    };
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(2);
    while std::time::Instant::now() < deadline && (is_any_running() || is_any_port_taken()) {
        std::thread::sleep(std::time::Duration::from_millis(10));
    }
}
