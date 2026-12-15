use crate::engine::EngineHandle;
use crate::session::{self, CommandPolicy};
use crate::transport::Transport;

/// Accept connections forever and run one session per connection.
pub async fn serve<T: Transport>(mut transport: T, engine: EngineHandle, policy: CommandPolicy) {
    loop {
        match transport.accept().await {
            Ok((connection, peer)) => {
                tracing::debug!("client connected from {peer}");
                tokio::spawn(session::run(connection, engine.clone(), policy));
            }
            Err(error) => tracing::warn!("accept failed: {error}"),
        }
    }
}
