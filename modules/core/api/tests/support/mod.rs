use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use serde_json::Value;

pub fn journal_folder(name: &str) -> PathBuf {
    let path = std::env::temp_dir().join(format!("lucy_journal_{name}_{}", std::process::id()));
    let _ = fs::remove_dir_all(&path);
    path
}

pub fn journal_lines(path: &Path, enough: impl Fn(&[Value]) -> bool) -> Vec<Value> {
    let deadline = Instant::now() + Duration::from_secs(5);
    loop {
        let text = fs::read_to_string(path).unwrap_or_default();
        if text.ends_with('\n') {
            let lines: Vec<Value> = text
                .lines()
                .map(|line| serde_json::from_str(line).unwrap())
                .collect();
            if enough(&lines) {
                return lines;
            }
        }
        assert!(Instant::now() < deadline, "the journal holds only: {text}");
        std::thread::sleep(Duration::from_millis(10));
    }
}
