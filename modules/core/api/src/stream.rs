use axum::extract::State;
use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::response::Response;
use tokio::sync::broadcast::error::RecvError;

use crate::frame::JointFrame;
use crate::robot::RobotLink;

pub async fn robot_stream(ws: WebSocketUpgrade, State(link): State<RobotLink>) -> Response {
    ws.on_upgrade(move |socket| serve(socket, link))
}

async fn serve(mut socket: WebSocket, link: RobotLink) {
    let mut states = link.states.subscribe();
    loop {
        tokio::select! {
            incoming = socket.recv() => match incoming {
                Some(Ok(Message::Binary(bytes))) => {
                    if let Ok(target) = JointFrame::decode(&bytes) {
                        link.targets.send_replace(Some(target));
                    }
                }
                Some(Ok(_)) => {}
                _ => return,
            },
            state = states.recv() => match state {
                Ok(state) => {
                    if socket.send(Message::Binary(state.encode().into())).await.is_err() {
                        return;
                    }
                }
                Err(RecvError::Lagged(_)) => {}
                Err(RecvError::Closed) => return,
            },
        }
    }
}
