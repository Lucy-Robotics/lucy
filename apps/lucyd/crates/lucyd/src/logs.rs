use std::collections::VecDeque;
use std::fs::{File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

const KEPT_LINES: usize = 500;
const MAX_FILE_BYTES: u64 = 10 * 1024 * 1024;

#[derive(Default)]
pub struct UnitLog {
    lines: Mutex<VecDeque<String>>,
    file: Mutex<Option<LogFile>>,
}

struct LogFile {
    path: PathBuf,
    file: File,
    bytes: u64,
}

impl LogFile {
    fn open(path: &Path) -> std::io::Result<LogFile> {
        let file = OpenOptions::new().create(true).append(true).open(path)?;
        let bytes = file.metadata()?.len();
        Ok(LogFile {
            path: path.to_path_buf(),
            file,
            bytes,
        })
    }

    fn write(&mut self, line: &str) -> std::io::Result<()> {
        writeln!(self.file, "{line}")?;
        self.bytes += line.len() as u64 + 1;
        if self.bytes >= MAX_FILE_BYTES {
            std::fs::rename(&self.path, self.path.with_extension("log.old"))?;
            *self = LogFile::open(&self.path)?;
        }
        Ok(())
    }
}

impl UnitLog {
    pub fn open_file(&self, path: &Path) {
        if let Some(dir) = path.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        *self.file.lock().unwrap() = LogFile::open(path).ok();
    }

    pub fn push(&self, line: String) {
        if let Some(file) = self.file.lock().unwrap().as_mut() {
            let _ = file.write(&line);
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

    #[test]
    fn a_full_file_is_set_aside_once() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("demo.unit@arm.log");
        let log = UnitLog::default();
        log.open_file(&path);
        log.push("x".repeat(MAX_FILE_BYTES as usize));
        log.push("next".into());
        assert_eq!(std::fs::read_to_string(&path).unwrap(), "next\n");
        let old = dir.path().join("demo.unit@arm.log.old");
        assert_eq!(std::fs::metadata(old).unwrap().len(), MAX_FILE_BYTES + 1);
    }
}
