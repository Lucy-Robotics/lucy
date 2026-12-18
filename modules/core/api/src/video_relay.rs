use axum::body::Bytes;
use axum::extract::ws::{Message, WebSocket};
use tokio::sync::watch;

const MAX_IN_FLIGHT: usize = 2;

pub async fn relay(mut socket: WebSocket, mut newest: watch::Receiver<Option<Bytes>>) {
    let mut in_flight = 0;
    loop {
        tokio::select! {
            changed = newest.changed(), if in_flight < MAX_IN_FLIGHT => {
                if changed.is_err() {
                    return;
                }
                let frame = newest.borrow_and_update().clone();
                let Some(frame) = frame else { continue };
                if socket.send(Message::Binary(frame)).await.is_err() {
                    return;
                }
                in_flight += 1;
            }
            incoming = socket.recv() => match incoming {
                Some(Ok(Message::Close(_))) | Some(Err(_)) | None => return,
                Some(Ok(Message::Text(_))) => in_flight = in_flight.saturating_sub(1),
                Some(Ok(_)) => {}
            },
        }
    }
}
