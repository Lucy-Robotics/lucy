use std::path::PathBuf;
use std::sync::Arc;

use lucy_api::routes::RouteTable;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let port = std::env::var("LUCY_API_PORT").unwrap_or_else(|_| "9180".into());
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await?;
    #[cfg(feature = "ros")]
    let link = lucy_api::ros_link::start()?;
    #[cfg(not(feature = "ros"))]
    let link = lucy_api::loopback::loopback();
    let app = lucy_api::router(link).merge(lucy_api::routes::router(Arc::new(route_table())));
    Ok(axum::serve(listener, app).await?)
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
