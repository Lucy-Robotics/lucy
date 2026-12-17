#[tokio::main]
async fn main() -> std::io::Result<()> {
    let port = std::env::var("LUCY_API_PORT").unwrap_or_else(|_| "9180".into());
    let listener = tokio::net::TcpListener::bind(format!("127.0.0.1:{port}")).await?;
    lucy_api::serve(listener).await
}
