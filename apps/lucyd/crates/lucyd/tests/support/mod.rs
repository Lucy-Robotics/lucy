#![allow(dead_code)]

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitStatus, Stdio};
use std::time::{Duration, Instant};

use futures_util::stream::{SplitSink, SplitStream};
use futures_util::{SinkExt, StreamExt};
use lucyd_proto::address::{address_file, ws_address_file};
use lucyd_proto::{
    ActiveState, Client, Command as Request, Event, Reply, ServerMessage, UnitDetail,
};
use tempfile::TempDir;
use tokio::net::TcpStream;
use tokio::sync::mpsc::UnboundedReceiver;
use tokio_tungstenite::connect_async;
use tokio_tungstenite::tungstenite::client::IntoClientRequest;
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::WebSocketStream;

pub const TEST_UNIT: &str = env!("CARGO_BIN_EXE_lucyd-test-unit");
const LUCYD: &str = env!("CARGO_BIN_EXE_lucyd");
pub const PATIENCE: Duration = Duration::from_secs(15);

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

    pub async fn wait_for_snapshot<T>(
        &self,
        what: &str,
        find: impl Fn(&serde_json::Value) -> Option<T>,
    ) -> (serde_json::Value, T) {
        let path = self.file(".lucy/run/instances.json");
        let deadline = Instant::now() + PATIENCE;
        loop {
            let snapshot: serde_json::Value = std::fs::read_to_string(&path)
                .ok()
                .and_then(|text| serde_json::from_str(&text).ok())
                .unwrap_or_default();
            if let Some(found) = find(&snapshot) {
                return (snapshot, found);
            }
            assert!(Instant::now() < deadline, "{what}: {snapshot}");
            tokio::time::sleep(Duration::from_millis(20)).await;
        }
    }
}

pub fn exec(arguments: &[&str]) -> String {
    let mut words = vec![format!("'{TEST_UNIT}'")];
    words.extend(arguments.iter().map(|argument| format!("'{argument}'")));
    format!("[{}]", words.join(", "))
}

pub fn start(unit: &str) -> Request {
    Request::Start {
        unit: unit.into(),
        args: vec![],
    }
}

pub struct Daemon {
    process: Child,
    pub client: Client,
    pub ws_address: std::net::SocketAddr,
    events: UnboundedReceiver<Event>,
    pub states: BTreeMap<String, ActiveState>,
    pub history: Vec<(String, ActiveState)>,
}

impl Daemon {
    pub async fn start(workspace: &Workspace) -> Daemon {
        Daemon::attach(Daemon::spawn(workspace), workspace).await
    }

    pub fn spawn(workspace: &Workspace) -> Headless {
        Daemon::spawn_with(workspace, &[])
    }

    pub fn spawn_with(workspace: &Workspace, run_args: &[&str]) -> Headless {
        Daemon::launch(workspace, run_args, &[], Stdio::inherit())
    }

    pub fn spawn_with_env(workspace: &Workspace, env: &[(&str, &str)]) -> Headless {
        Daemon::launch(workspace, &[], env, Stdio::inherit())
    }

    pub fn spawn_with_stderr(workspace: &Workspace, stderr: impl Into<Stdio>) -> Headless {
        Daemon::launch(workspace, &[], &[], stderr)
    }

    fn launch(
        workspace: &Workspace,
        run_args: &[&str],
        env: &[(&str, &str)],
        stderr: impl Into<Stdio>,
    ) -> Headless {
        Headless(Some(
            Command::new(LUCYD)
                .stderr(stderr)
                .arg("--workspace")
                .arg(workspace.path())
                .args([
                    "run",
                    "--listen",
                    "127.0.0.1:0",
                    "--ws-listen",
                    "127.0.0.1:0",
                ])
                .args(run_args)
                .envs(env.iter().copied())
                .stdin(Stdio::null())
                .spawn()
                .unwrap(),
        ))
    }

    pub async fn attach(mut headless: Headless, workspace: &Workspace) -> Daemon {
        let address = wait_for_address_file(&address_file(workspace.path())).await;
        let ws_address = wait_for_address_file(&ws_address_file(workspace.path())).await;
        let (client, events) = Client::connect(address).await.unwrap();
        client.hello().await.unwrap();
        client.request(Request::Subscribe).await.unwrap();
        Daemon {
            process: headless.0.take().unwrap(),
            client,
            ws_address,
            events,
            states: BTreeMap::new(),
            history: Vec::new(),
        }
    }

    pub fn pid(&self) -> u32 {
        self.process.id()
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

    pub async fn shutdown(self) {
        self.client.request(Request::Shutdown).await.unwrap();
        self.exited().await;
    }

    pub async fn terminate(self) -> ExitStatus {
        terminate(&self.process);
        self.exited().await
    }

    pub async fn exited(mut self) -> ExitStatus {
        let deadline = Instant::now() + PATIENCE;
        loop {
            if let Some(status) = self.process.try_wait().unwrap() {
                return status;
            }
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
        stop(&mut self.process);
    }
}

fn stop(process: &mut Child) {
    if !matches!(process.try_wait(), Ok(None)) {
        return;
    }
    terminate(process);
    let deadline = Instant::now() + PATIENCE;
    while matches!(process.try_wait(), Ok(None)) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(50));
    }
    let _ = process.kill();
    let _ = process.wait();
}

#[cfg(unix)]
fn terminate(process: &Child) {
    unsafe {
        libc::kill(process.id() as i32, libc::SIGTERM);
    }
}

#[cfg(windows)]
fn terminate(_process: &Child) {}

pub struct Headless(Option<Child>);

impl Headless {
    pub fn exit_status(&mut self) -> Option<ExitStatus> {
        self.0.as_mut().unwrap().try_wait().unwrap()
    }

    pub async fn wait_exit(&mut self, still_running: &str) -> ExitStatus {
        let deadline = Instant::now() + PATIENCE;
        loop {
            if let Some(status) = self.exit_status() {
                return status;
            }
            assert!(Instant::now() < deadline, "{still_running}");
            tokio::time::sleep(Duration::from_millis(20)).await;
        }
    }
}

impl Drop for Headless {
    fn drop(&mut self) {
        if let Some(process) = &mut self.0 {
            stop(process);
        }
    }
}

async fn wait_for_address_file(path: &Path) -> std::net::SocketAddr {
    let deadline = Instant::now() + PATIENCE;
    loop {
        if let Some(address) = std::fs::read_to_string(path)
            .ok()
            .and_then(|text| text.trim().parse().ok())
        {
            return address;
        }
        assert!(
            Instant::now() < deadline,
            "lucyd never wrote {}",
            path.display()
        );
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
}

type ClientStream = tokio_tungstenite::MaybeTlsStream<TcpStream>;

/// A WebSocket client speaking the lucyd protocol, for integration tests.
pub struct WsClient {
    write: SplitSink<WebSocketStream<ClientStream>, Message>,
    read: SplitStream<WebSocketStream<ClientStream>>,
    next_id: u64,
}

impl WsClient {
    pub async fn connect(address: std::net::SocketAddr) -> Result<WsClient, String> {
        Self::connect_with_origin(address, Some("http://localhost:4004")).await
    }

    pub async fn connect_with_origin(
        address: std::net::SocketAddr,
        origin: Option<&str>,
    ) -> Result<WsClient, String> {
        let url = format!("ws://{address}/");
        let mut request = url
            .into_client_request()
            .map_err(|error| error.to_string())?;
        if let Some(origin) = origin {
            request.headers_mut().insert(
                "Origin",
                origin
                    .parse()
                    .map_err(|_| "bad origin header".to_string())?,
            );
        }
        let connected = connect_async(request).await;
        let (ws, _response) = connected.map_err(|error| error.to_string())?;
        let (write, read) = ws.split();
        Ok(WsClient {
            write,
            read,
            next_id: 0,
        })
    }

    pub async fn send_text(&mut self, text: &str) -> Result<(), String> {
        self.write
            .send(Message::text(text))
            .await
            .map_err(|error| error.to_string())
    }

    /// Send a command and wait for its response, skipping interleaved events.
    pub async fn request(&mut self, command: Request) -> Result<Reply, String> {
        self.next_id += 1;
        let id = self.next_id;
        let line = serde_json::to_string(&lucyd_proto::Request { id, command }).unwrap();
        self.send_text(&line).await?;
        loop {
            match self.recv().await? {
                ServerMessage::Response {
                    id: got,
                    reply,
                    error,
                } if got == id => {
                    return match (reply, error) {
                        (Some(reply), None) => Ok(reply),
                        (_, Some(error)) => Err(error),
                        _ => Err("malformed response".into()),
                    };
                }
                _ => continue,
            }
        }
    }

    pub async fn recv(&mut self) -> Result<ServerMessage, String> {
        loop {
            match self.read.next().await {
                None => return Err("websocket closed".into()),
                Some(Err(error)) => return Err(error.to_string()),
                Some(Ok(Message::Text(text))) => {
                    return serde_json::from_str(&text).map_err(|error| error.to_string());
                }
                Some(Ok(Message::Close(_))) => return Err("websocket closed".into()),
                Some(Ok(_)) => continue,
            }
        }
    }

    pub async fn wait_for_event(&mut self, wanted: impl Fn(&Event) -> bool) -> Event {
        let deadline = Instant::now() + PATIENCE;
        loop {
            assert!(Instant::now() < deadline, "timed out waiting for an event");
            match self.recv().await {
                Ok(ServerMessage::Event { event }) if wanted(&event) => return event,
                Ok(_) => continue,
                Err(error) => panic!("websocket error while waiting for an event: {error}"),
            }
        }
    }
}

#[cfg(unix)]
pub fn is_alive(pid: u32) -> bool {
    unsafe { libc::kill(pid as i32, 0) == 0 }
}

#[cfg(windows)]
pub fn is_alive(pid: u32) -> bool {
    use windows_sys::Win32::Foundation::{CloseHandle, WAIT_TIMEOUT};
    use windows_sys::Win32::System::Threading::{
        OpenProcess, WaitForSingleObject, PROCESS_SYNCHRONIZE,
    };
    unsafe {
        let process = OpenProcess(PROCESS_SYNCHRONIZE, 0, pid);
        if process.is_null() {
            return false;
        }
        let running = WaitForSingleObject(process, 0) == WAIT_TIMEOUT;
        CloseHandle(process);
        running
    }
}

pub fn free_port() -> u16 {
    std::net::TcpListener::bind("127.0.0.1:0")
        .unwrap()
        .local_addr()
        .unwrap()
        .port()
}
