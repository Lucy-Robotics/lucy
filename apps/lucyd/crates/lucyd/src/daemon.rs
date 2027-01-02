use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::time::Duration;

use anyhow::{bail, Context, Result};
use lucyd_proto::address::{address_file, ws_address_file};
use lucyd_proto::{Client, Command};
use tokio::net::TcpListener;
use tokio::sync::watch;
use tokio::time::Instant;

use crate::registry::Registry;
use crate::session::CommandPolicy;
use crate::transport::TcpTransport;
use crate::workspace_lock::WorkspaceLock;
use crate::ws::WsTransport;
use crate::{engine, ros_logs, server, signal};

const PROBE_TIMEOUT: Duration = Duration::from_secs(1);
/// How long the sessions get to send their last answers once the engine stops.
const DRAIN_TIMEOUT: Duration = Duration::from_secs(2);

pub async fn run(
    workspace: &Path,
    listen: SocketAddr,
    ws_listen: Option<SocketAddr>,
    public_listen: Option<SocketAddr>,
) -> Result<()> {
    refuse_if_running(workspace).await?;
    let registry = Registry::load(workspace).context("cannot load the module manifests")?;
    let _lock = WorkspaceLock::acquire(workspace)?;
    ros_logs::remove_old(&registry.runtime);
    let listener = TcpListener::bind(listen)
        .await
        .with_context(|| format!("cannot listen on {listen}"))?;
    let bound = listener.local_addr()?;
    let _address = AddressFile::write(address_file(workspace), bound)?;
    tracing::info!("lucyd listening on {bound} for {}", workspace.display());

    // The WebSocket listener is best effort: another workspace's daemon may
    // already hold the default port, and TCP must keep working regardless.
    let mut ws_listener = None;
    let mut _ws_address = None;
    if let Some(addr) = ws_listen {
        match TcpListener::bind(addr).await {
            Ok(listener) => {
                let bound = listener.local_addr()?;
                _ws_address = Some(AddressFile::write(ws_address_file(workspace), bound)?);
                tracing::info!("lucyd websocket listening on {bound}");
                ws_listener = Some(listener);
            }
            Err(error) => {
                tracing::warn!("cannot listen on {addr} for websockets: {error}");
            }
        }
    }

    let mut public_listener = None;
    if let Some(addr) = public_listen {
        let listener = TcpListener::bind(addr)
            .await
            .with_context(|| format!("cannot listen on {addr} for the public"))?;
        tracing::info!("lucyd public websocket listening on {addr}: emulated robots only");
        public_listener = Some(listener);
    }

    let (handle, mut engine_task) = engine::spawn(registry)?;
    let (stop, stopped) = watch::channel(false);
    let mut servers = vec![tokio::spawn(server::serve(
        TcpTransport::new(listener),
        handle.clone(),
        CommandPolicy::Full,
        stopped.clone(),
    ))];
    if let Some(listener) = ws_listener {
        servers.push(tokio::spawn(server::serve(
            WsTransport::new(listener),
            handle.clone(),
            CommandPolicy::Full,
            stopped.clone(),
        )));
    }
    if let Some(listener) = public_listener {
        servers.push(tokio::spawn(server::serve(
            WsTransport::public(listener),
            handle.clone(),
            CommandPolicy::Public,
            stopped,
        )));
    }
    tokio::select! {
        _ = &mut engine_task => {}
        _ = signal::terminated() => {
            tracing::info!("stopping every unit");
            let _ = handle.request(Command::Shutdown).await;
            let _ = engine_task.await;
        }
    }
    // Leaving drops the runtime: let the sessions send the shutdown answer first.
    let _ = stop.send(true);
    let deadline = Instant::now() + DRAIN_TIMEOUT;
    for mut server_task in servers {
        if tokio::time::timeout_at(deadline, &mut server_task)
            .await
            .is_err()
        {
            server_task.abort();
        }
    }
    tracing::info!("lucyd stopped");
    Ok(())
}

async fn refuse_if_running(workspace: &Path) -> Result<()> {
    let Some(previous) = std::fs::read_to_string(address_file(workspace))
        .ok()
        .and_then(|text| text.trim().parse::<SocketAddr>().ok())
    else {
        return Ok(());
    };
    let answered = tokio::time::timeout(PROBE_TIMEOUT, async {
        let (client, _events) = Client::connect(previous).await?;
        client.hello().await
    })
    .await;
    if matches!(answered, Ok(Ok(_))) {
        bail!("another lucyd already serves this workspace on {previous}");
    }
    Ok(())
}

struct AddressFile(PathBuf);

impl AddressFile {
    fn write(path: PathBuf, address: SocketAddr) -> Result<AddressFile> {
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        std::fs::write(&path, format!("{address}\n"))
            .with_context(|| format!("cannot write {}", path.display()))?;
        Ok(AddressFile(path))
    }
}

impl Drop for AddressFile {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}
