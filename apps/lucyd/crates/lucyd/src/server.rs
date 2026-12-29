use tokio::sync::watch;
use tokio::task::JoinSet;

use crate::engine::EngineHandle;
use crate::session::{self, CommandPolicy};
use crate::transport::Transport;

/// Accept connections and run one session per connection until `stop` turns
/// true, then wait for every session to flush the answers it still owes.
pub async fn serve<T: Transport>(
    mut transport: T,
    engine: EngineHandle,
    policy: CommandPolicy,
    mut stop: watch::Receiver<bool>,
) {
    let mut sessions = JoinSet::new();
    let session_stop = stop.clone();
    loop {
        tokio::select! {
            accepted = transport.accept() => match accepted {
                Ok((connection, peer)) => {
                    tracing::debug!("client connected from {peer}");
                    sessions.spawn(session::run(
                        connection,
                        engine.clone(),
                        policy,
                        session_stop.clone(),
                    ));
                }
                Err(error) => tracing::warn!("accept failed: {error}"),
            },
            Some(_) = sessions.join_next() => {}
            _ = stop.wait_for(|stopped| *stopped) => break,
        }
    }
    while sessions.join_next().await.is_some() {}
}
