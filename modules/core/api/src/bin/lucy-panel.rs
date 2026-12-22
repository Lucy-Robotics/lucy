use std::net::SocketAddr;
use std::path::PathBuf;

use lucy_api::panel_host::{Setting, listen};
use tokio::task::JoinSet;

/// The control panel of an installed Lucy: it runs without a robot, and lucyd keeps it up.
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let folder = |name| std::env::var_os(name).map(PathBuf::from);
    let panel = folder("LUCY_PANEL_DIR").ok_or("LUCY_PANEL_DIR is not set")?;
    let workspace = folder("LUCY_WORKSPACE").ok_or("LUCY_WORKSPACE is not set")?;
    let port = std::env::var("PORT_CONTROL_PANEL").unwrap_or_else(|_| "4004".into());
    let setting = Setting::from_env()?;
    let host = setting.host();
    let listeners = listen(host, port.parse()?)
        .await
        .map_err(|e| format!("Control Panel port {port} (PORT_CONTROL_PANEL): {e}"))?;
    println!("Control Panel: http://localhost:{port}, open on {host}");
    let app = lucy_api::panel::router(&panel, workspace.join(".lucy/run"), setting.router());
    let app = lucy_api::origin::refuse_foreign_websites(app)
        .into_make_service_with_connect_info::<SocketAddr>();
    let mut servers = JoinSet::new();
    for listener in listeners {
        servers.spawn(axum::serve(listener, app.clone()).into_future());
    }
    while let Some(ended) = servers.join_next().await {
        ended??;
    }
    Ok(())
}
