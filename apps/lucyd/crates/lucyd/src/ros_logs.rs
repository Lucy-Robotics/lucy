use std::fs::{self, DirEntry};
use std::io;
use std::path::{Path, PathBuf};
use std::time::Duration;

pub const VARIABLE: &str = "ROS_LOG_DIR";
const KEPT: Duration = Duration::from_secs(7 * 24 * 3600);

/// Not `~/.ros/log`, which every ROS program of the computer shares.
pub fn folder(runtime: &Path) -> PathBuf {
    runtime.join("logs").join("ros")
}

/// ROS writes a folder per launch and a file per node, and never removes them.
pub fn remove_old(runtime: &Path) {
    let entries = fs::read_dir(folder(runtime))
        .into_iter()
        .flatten()
        .flatten();
    for entry in entries.filter(|entry| is_old(entry).unwrap_or(false)) {
        let path = entry.path();
        if let Err(error) = fs::remove_file(&path).or_else(|_| fs::remove_dir_all(&path)) {
            tracing::warn!("cannot remove {}: {error}", path.display());
        }
    }
}

fn is_old(entry: &DirEntry) -> io::Result<bool> {
    let age = entry.metadata()?.modified()?.elapsed();
    Ok(age.is_ok_and(|age| age > KEPT))
}
