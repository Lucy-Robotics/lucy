#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let port = std::env::var("LUCY_API_PORT").unwrap_or_else(|_| "9180".into());
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await?;
    #[cfg(feature = "ros")]
    let link = lucy_api::ros_link::start()?;
    #[cfg(not(feature = "ros"))]
    let link = lucy_api::loopback::loopback();
    Ok(lucy_api::serve(listener, link).await?)
}
