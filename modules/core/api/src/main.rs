use std::path::PathBuf;
use std::sync::Arc;

use lucy_api::routes::RouteTable;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let port = std::env::var("PORT_API").unwrap_or_else(|_| "9180".into());
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await?;
    let routes = Arc::new(route_table());
    #[cfg(feature = "ros")]
    let app = {
        let ros = lucy_api::ros_link::start()?;
        let video = lucy_api::video::router(ros.node.clone(), routes.clone());
        if let Some(home) = std::env::home_dir() {
            let path = lucy_api::journal::default_path(|name| std::env::var(name).ok(), &home);
            ros.link.journal.open(path);
        }
        lucy_api::ros_delegation::start(
            ros.node.clone(),
            ros.link.clone(),
            routes.clone(),
            ros.delegations,
        );
        let webrtc = lucy_api::webrtc::router(ros.node.clone(), routes.clone());
        let bridge = lucy_api::bridge::BridgeState::new(ros.node, routes.clone(), ros.link.clone());
        lucy_api::router(ros.link)
            .merge(lucy_api::bridge::router(bridge))
            .merge(video)
            .merge(webrtc)
    };
    #[cfg(not(feature = "ros"))]
    let app = lucy_api::router(lucy_api::loopback::loopback());
    let app = app.merge(lucy_api::routes::router(routes));
    let api = axum::serve(listener, app.clone()).into_future();
    let Some(panel) = std::env::var_os("LUCY_PANEL_DIR").map(PathBuf::from) else {
        return Ok(api.await?);
    };
    let port = std::env::var("PORT_CONTROL_PANEL").unwrap_or_else(|_| "4004".into());
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}"))
        .await
        .map_err(|e| format!("Control Panel port {port} (PORT_CONTROL_PANEL): {e}"))?;
    println!("Control Panel: http://localhost:{port}");
    let panel = axum::serve(listener, lucy_api::panel::router(&panel, app)).into_future();
    tokio::try_join!(api, panel)?;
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
