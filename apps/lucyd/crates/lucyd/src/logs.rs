use std::collections::VecDeque;
use std::fs::{File, OpenOptions};
use std::io::Write;
use std::path::Path;
use std::sync::Mutex;

const KEPT_LINES: usize = 500;

#[derive(Default)]
pub struct UnitLog {
    lines: Mutex<VecDeque<String>>,
    file: Mutex<Option<File>>,
}

impl UnitLog {
    pub fn open_file(&self, path: &Path) {
        if let Some(dir) = path.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        let file = OpenOptions::new().create(true).append(true).open(path).ok();
        *self.file.lock().unwrap() = file;
    }

    pub fn push(&self, line: String) {
        if let Some(file) = self.file.lock().unwrap().as_mut() {
            let _ = writeln!(file, "{line}");
        }
        let mut lines = self.lines.lock().unwrap();
        if lines.len() == KEPT_LINES {
            lines.pop_front();
        }
        lines.push_back(line);
    }

    pub fn tail(&self, count: usize) -> Vec<String> {
        let lines = self.lines.lock().unwrap();
        lines
            .iter()
            .skip(lines.len().saturating_sub(count))
            .cloned()
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_only_the_latest_lines() {
        let log = UnitLog::default();
        for i in 0..KEPT_LINES + 3 {
            log.push(i.to_string());
        }
        let tail = log.tail(KEPT_LINES + 10);
        assert_eq!(tail.len(), KEPT_LINES);
        assert_eq!(tail.first().map(String::as_str), Some("3"));
        assert_eq!(
            log.tail(2),
            [(KEPT_LINES + 1).to_string(), (KEPT_LINES + 2).to_string()]
        );
    }
}
