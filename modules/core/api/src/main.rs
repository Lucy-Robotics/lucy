use std::net::Ipv4Addr;
use std::path::PathBuf;
use std::sync::Arc;

use lucy_api::panel_host;
use lucy_api::routes::RouteTable;
use tokio::task::JoinSet;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let port = std::env::var("PORT_API").unwrap_or_else(|_| "9180".into());
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await?;
    let routes = Arc::new(route_table());
    #[cfg(feature = "ros")]
    let app = {
        let ros = lucy_api::ros_link::start()?;
        let video = lucy_api::video::router(ros.node.clone(), routes.clone());
        let bridge = lucy_api::bridge::BridgeState::new(ros.node, routes.clone(), ros.link.clone());
        lucy_api::router(ros.link)
            .merge(lucy_api::bridge::router(bridge))
            .merge(video)
    };
    #[cfg(not(feature = "ros"))]
    let app = lucy_api::router(lucy_api::loopback::loopback());
    let app = app.merge(lucy_api::routes::router(routes));
    let panel_dir = std::env::var_os("LUCY_PANEL_DIR").map(PathBuf::from);
    let default_host = std::env::var("LUCY_PANEL_HOST").unwrap_or_default();
    let default_host = match default_host.trim() {
        "" => Ipv4Addr::LOCALHOST,
        host => host
            .parse()
            .map_err(|e| format!("LUCY_PANEL_HOST {host}: {e}"))?,
    };
    let host_file = std::env::home_dir().map(|home| {
        lucy_api::panel_host::data_dir(|name| std::env::var(name).ok(), &home).join("panel_host")
    });
    let app = match &host_file {
        Some(file) => app.merge(panel_host::router(file.clone(), default_host)),
        None => app,
    };
    let public_names = std::env::var("VITE_ALLOWED_HOST").unwrap_or_default();
    let app = lucy_api::origin::refuse_foreign_websites(app, &public_names);
    let mut servers = JoinSet::new();
    servers.spawn(axum::serve(listener, app.clone()).into_future());
    if let Some(panel) = panel_dir {
        let port = std::env::var("PORT_CONTROL_PANEL").unwrap_or_else(|_| "4004".into());
        let host = host_file
            .and_then(|file| panel_host::saved(&file))
            .unwrap_or(default_host);
        let listeners = panel_host::listen(host, port.parse()?)
            .await
            .map_err(|e| format!("Control Panel port {port} (PORT_CONTROL_PANEL): {e}"))?;
        println!("Control Panel: http://localhost:{port}, open on {host}");
        let panel = lucy_api::panel::router(&panel, app);
        for listener in listeners {
            servers.spawn(axum::serve(listener, panel.clone()).into_future());
        }
    }
    while let Some(ended) = servers.join_next().await {
        ended??;
    }
    Ok(())
}

fn route_table() -> RouteTable {
    let root = std::env::var_os("LUCY_ROOT").or_else(|| std::env::var_os("PIXI_PROJECT_ROOT"));
    let Some(root) = root.map(PathBuf::from) else {
        eprintln!("lucy-api: neither LUCY_ROOT nor PIXI_PROJECT_ROOT is set, no module routes");
        return RouteTable::default();
    };
    RouteTable::load(&root).unwrap_or_else(|e| {
        eprintln!("lucy-api: no module routes, {e}");
        RouteTable::default()
    })
}
