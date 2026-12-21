use std::fs::{self, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::sync::{Arc, OnceLock, mpsc};
use std::time::{SystemTime, UNIX_EPOCH};

use axum::http::HeaderMap;
use serde::Deserialize;
use serde_json::json;

pub const MAX_BYTES: u64 = 5 * 1024 * 1024;
const MAX_FIELD_CHARS: usize = 200;
const FORWARDED_FOR: &str = "x-forwarded-for";
const LOCAL: &str = "local";

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Caller {
    pub client: String,
    pub address: String,
}

/// `?client_id=`: the id a client gives itself, the same on all its sockets.
#[derive(Deserialize)]
pub struct ClientQuery {
    #[serde(default)]
    pub client_id: String,
}

impl Caller {
    pub fn new(client: &str, headers: &HeaderMap) -> Self {
        let nearest_proxy = headers.get_all(FORWARDED_FOR).iter().next_back();
        let address = nearest_proxy
            .and_then(|value| value.to_str().ok())
            .and_then(|value| value.rsplit(',').next())
            .map(str::trim)
            .map(|address| address.strip_prefix("::ffff:").unwrap_or(address))
            .filter(|address| !address.is_empty())
            .unwrap_or(LOCAL);
        Self {
            client: client.to_owned(),
            address: address.to_owned(),
        }
    }
}

#[derive(Clone, Default)]
pub struct Journal {
    lines: Arc<OnceLock<mpsc::Sender<String>>>,
}

impl Journal {
    pub fn open(&self, path: PathBuf) {
        let (lines, pending) = mpsc::channel();
        if self.lines.set(lines).is_ok() {
            std::thread::spawn(move || write_lines(&path, &pending));
        }
    }

    pub fn record(&self, caller: &Caller, action: &str, target: &str, error: &str) {
        let Some(lines) = self.lines.get() else {
            return;
        };
        let at_ms = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_or(0, |since| since.as_millis() as u64);
        let line = json!({
            "at_ms": at_ms,
            "client": shortened(&caller.client),
            "address": shortened(&caller.address),
            "action": action,
            "target": shortened(target),
            "error": shortened(error),
        });
        let _ = lines.send(format!("{line}\n"));
    }
}

pub fn default_path(var: impl Fn(&str) -> Option<String>, home: &Path) -> PathBuf {
    let set = |name| var(name).map(|value| value.trim().to_owned());
    let data = match set("LUCY_DATA_DIR").filter(|dir| !dir.is_empty()) {
        Some(dir) => match dir.strip_prefix("~/") {
            Some(rest) => home.join(rest),
            None => PathBuf::from(dir),
        },
        None => set("XDG_DATA_HOME")
            .map(PathBuf::from)
            .filter(|dir| dir.is_absolute())
            .unwrap_or_else(|| home.join(".local").join("share"))
            .join("lucy"),
    };
    data.join("journal").join("api.jsonl")
}

fn shortened(text: &str) -> String {
    text.chars().take(MAX_FIELD_CHARS).collect()
}

fn write_lines(path: &Path, lines: &mpsc::Receiver<String>) {
    let mut failing = false;
    for line in lines {
        let written = append(path, &line);
        if let Err(e) = &written
            && !failing
        {
            eprintln!(
                "lucy-api: the journal {} is not written: {e}",
                path.display()
            );
        }
        failing = written.is_err();
    }
}

fn append(path: &Path, line: &str) -> io::Result<()> {
    if let Some(folder) = path.parent() {
        fs::create_dir_all(folder)?;
    }
    if fs::metadata(path).is_ok_and(|file| file.len() + line.len() as u64 > MAX_BYTES) {
        fs::rename(path, path.with_extension("jsonl.1"))?;
    }
    OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)?
        .write_all(line.as_bytes())
}
