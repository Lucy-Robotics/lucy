#![allow(dead_code)]

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

use lucyd_proto::address::address_file;
use lucyd_proto::{ActiveState, Client, Command as Request, Event, Reply, UnitDetail};
use tempfile::TempDir;
use tokio::sync::mpsc::UnboundedReceiver;

pub const TEST_UNIT: &str = env!("CARGO_BIN_EXE_lucyd-test-unit");
const LUCYD: &str = env!("CARGO_BIN_EXE_lucyd");
const PATIENCE: Duration = Duration::from_secs(15);

pub struct Workspace {
    pub dir: TempDir,
}

impl Workspace {
    pub fn with_module(units_toml: &str) -> Workspace {
        let dir = tempfile::tempdir().unwrap();
        let config = dir.path().join("installer");
        std::fs::create_dir_all(&config).unwrap();
        std::fs::write(
            config.join("modules.json"),
            r#"{"modules":[{"id":"demo","module_type":"core","path":"demo"}]}"#,
        )
        .unwrap();
        std::fs::create_dir_all(dir.path().join("demo")).unwrap();
        std::fs::write(dir.path().join("demo").join("module.toml"), units_toml).unwrap();
        Workspace { dir }
    }

    pub fn path(&self) -> &Path {
        self.dir.path()
    }

    pub fn file(&self, name: &str) -> PathBuf {
        self.dir.path().join(name)
    }
}

pub fn exec(arguments: &[&str]) -> String {
    let mut words = vec![format!("'{TEST_UNIT}'")];
    words.extend(arguments.iter().map(|argument| format!("'{argument}'")));
    format!("[{}]", words.join(", "))
}

pub struct Daemon {
    process: Child,
    pub client: Client,
    events: UnboundedReceiver<Event>,
    pub states: BTreeMap<String, ActiveState>,
    pub history: Vec<(String, ActiveState)>,
}

impl Daemon {
    pub async fn start(workspace: &Workspace) -> Daemon {
        let process = Command::new(LUCYD)
            .arg("--workspace")
            .arg(workspace.path())
            .args(["run", "--listen", "127.0.0.1:0"])
            .stdin(Stdio::null())
            .spawn()
            .unwrap();
        let address = wait_for_address(workspace.path()).await;
        let (client, events) = Client::connect(address).await.unwrap();
        client.hello().await.unwrap();
        client.request(Request::Subscribe).await.unwrap();
        Daemon {
            process,
            client,
            events,
            states: BTreeMap::new(),
            history: Vec::new(),
        }
    }

    pub async fn send(&self, command: Request) -> Result<(), String> {
        self.client
            .request(command)
            .await
            .map(|_| ())
            .map_err(|e| e.to_string())
    }

    pub async fn wait_until(
        &mut self,
        what: &str,
        done: impl Fn(&BTreeMap<String, ActiveState>) -> bool,
    ) {
        let deadline = Instant::now() + PATIENCE;
        while !done(&self.states) {
            let left = deadline.saturating_duration_since(Instant::now());
            match tokio::time::timeout(left, self.events.recv()).await {
                Ok(Some(Event::State { unit, state, .. })) => {
                    self.states.insert(unit.clone(), state);
                    self.history.push((unit, state));
                }
                Ok(Some(_)) => {}
                Ok(None) | Err(_) => {
                    panic!("gave up waiting for {what}; states: {:?}", self.states)
                }
            }
        }
    }

    pub async fn wait_for(&mut self, unit: &str, state: ActiveState) {
        self.wait_until(&format!("{unit} to be {state:?}"), |states| {
            states.get(unit) == Some(&state)
        })
        .await;
    }

    pub fn drain(&mut self) {
        while let Ok(event) = self.events.try_recv() {
            if let Event::State { unit, state, .. } = event {
                self.states.insert(unit.clone(), state);
                self.history.push((unit, state));
            }
        }
    }

    pub async fn detail(&self, unit: &str) -> UnitDetail {
        match self
            .client
            .request(Request::Get { unit: unit.into() })
            .await
            .unwrap()
        {
            Reply::Unit { unit } => *unit,
            other => panic!("expected a unit, got {other:?}"),
        }
    }

    pub async fn count_logged(&self, unit: &str, text: &str) -> usize {
        self.detail(unit)
            .await
            .logs
            .iter()
            .filter(|line| line.contains(text))
            .count()
    }

    pub async fn wait_for_log(&self, unit: &str, text: &str) {
        let deadline = Instant::now() + PATIENCE;
        loop {
            let reply = self
                .client
                .request(Request::Get { unit: unit.into() })
                .await
                .unwrap();
            if let Reply::Unit { unit } = reply {
                if unit.logs.iter().any(|line| line.contains(text)) {
                    return;
                }
            }
            assert!(Instant::now() < deadline, "{unit} never logged `{text}`");
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
    }

    pub fn first_time(&self, unit: &str, state: ActiveState) -> usize {
        self.history
            .iter()
            .position(|entry| entry.0 == unit && entry.1 == state)
            .unwrap_or_else(|| panic!("{unit} never became {state:?}: {:?}", self.history))
    }

    pub async fn shutdown(mut self) {
        self.client.request(Request::Shutdown).await.unwrap();
        let deadline = Instant::now() + PATIENCE;
        while self.process.try_wait().unwrap().is_none() {
            assert!(
                Instant::now() < deadline,
                "lucyd did not exit after shutdown"
            );
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
    }
}

impl Drop for Daemon {
    fn drop(&mut self) {
        terminate(&self.process);
        let deadline = Instant::now() + PATIENCE;
        while matches!(self.process.try_wait(), Ok(None)) && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = self.process.kill();
        let _ = self.process.wait();
    }
}

#[cfg(unix)]
fn terminate(process: &Child) {
    unsafe {
        libc::kill(process.id() as i32, libc::SIGTERM);
    }
}

#[cfg(windows)]
fn terminate(_process: &Child) {}

async fn wait_for_address(workspace: &Path) -> std::net::SocketAddr {
    let deadline = Instant::now() + PATIENCE;
    loop {
        if let Some(address) = std::fs::read_to_string(address_file(workspace))
            .ok()
            .and_then(|text| text.trim().parse().ok())
        {
            return address;
        }
        assert!(Instant::now() < deadline, "lucyd never wrote its address");
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
}

#[cfg(unix)]
pub fn is_alive(pid: u32) -> bool {
    unsafe { libc::kill(pid as i32, 0) == 0 }
}

pub fn free_port() -> u16 {
    std::net::TcpListener::bind("127.0.0.1:0")
        .unwrap()
        .local_addr()
        .unwrap()
        .port()
}
