use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::time::Duration;

use anyhow::{bail, Context, Result};
use lucyd_proto::address::address_file;
use lucyd_proto::{Client, Command};
use tokio::net::TcpListener;
use tokio::sync::watch;
use tokio::time::Instant;

use crate::registry::Registry;
use crate::{engine, server, signal};

const PROBE_TIMEOUT: Duration = Duration::from_secs(1);
/// How long the sessions get to send their last answers once the engine stops.
const DRAIN_TIMEOUT: Duration = Duration::from_secs(2);

pub async fn run(workspace: &Path, listen: SocketAddr) -> Result<()> {
    refuse_if_running(workspace).await?;
    let registry = Registry::load(workspace).context("cannot load the module manifests")?;
    let listener = TcpListener::bind(listen)
        .await
        .with_context(|| format!("cannot listen on {listen}"))?;
    let bound = listener.local_addr()?;
    let _address = AddressFile::write(workspace, bound)?;
    tracing::info!("lucyd listening on {bound} for {}", workspace.display());

    let (handle, mut engine_task) = engine::spawn(registry);
    let (stop, stopped) = watch::channel(false);
    let mut server_task = tokio::spawn(server::serve(listener, handle.clone(), stopped));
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
    if tokio::time::timeout_at(deadline, &mut server_task)
        .await
        .is_err()
    {
        server_task.abort();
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
    fn write(workspace: &Path, address: SocketAddr) -> Result<AddressFile> {
        let path = address_file(workspace);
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
