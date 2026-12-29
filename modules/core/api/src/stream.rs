use std::sync::atomic::{AtomicU32, Ordering};
use std::time::Duration;

use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::{Query, State};
use axum::response::Response;
use serde::Deserialize;
use serde_json::json;
use tokio::sync::broadcast::error::RecvError;
use tokio::sync::oneshot;
use tokio::time::{Instant, interval_at, timeout};

use crate::frame::JointFrame;
use crate::robot::{ControlReply, Request, RobotLink, Target};

static NEXT_CLIENT: AtomicU32 = AtomicU32::new(1);
const NO_ROBOT: &str = "the robot link is not running";
const PING_PERIOD: Duration = Duration::from_secs(2);
/// A client that lost its network is still connected for TCP: it would keep control for minutes.
const LONGEST_SILENCE: Duration = Duration::from_secs(10);

#[derive(Deserialize)]
pub struct ClientQuery {
    #[serde(default)]
    client_id: String,
}

pub async fn robot_stream(
    ws: WebSocketUpgrade,
    State(link): State<RobotLink>,
    Query(query): Query<ClientQuery>,
) -> Response {
    let client_id = match query.client_id.is_empty() {
        true => format!("lucy_api_{}", NEXT_CLIENT.fetch_add(1, Ordering::Relaxed)),
        false => query.client_id,
    };
    ws.on_upgrade(move |socket| serve(socket, link, client_id))
}

async fn serve(mut socket: WebSocket, link: RobotLink, client_id: String) {
    link.socket_opened(&client_id);
    let hello = json!({ "client_id": client_id }).to_string();
    if socket.send(Message::Text(hello.into())).await.is_ok() {
        relay(&mut socket, &link, &client_id).await;
    }
    if !link.socket_closed(&client_id) {
        return;
    }
    let _ = link.requests.send(Request::Goodbye(client_id));
}

async fn relay(socket: &mut WebSocket, link: &RobotLink, client_id: &str) {
    let mut states = link.states.subscribe();
    let mut description = link.description.subscribe();
    if !description.borrow().is_empty() {
        description.mark_changed();
    }
    let mut joints = link.joint_names.subscribe();
    let mut knows_joints = !joints.borrow_and_update().is_empty();
    let mut pings = interval_at(Instant::now() + PING_PERIOD, PING_PERIOD);
    let mut last_heard = Instant::now();
    loop {
        let goes_on = tokio::select! {
            incoming = socket.recv() => {
                let goes_on = match incoming {
                    Some(Ok(Message::Binary(bytes))) => {
                        if knows_joints && joints.has_changed().unwrap_or(true) {
                            return;
                        }
                        if let Ok(frame) = JointFrame::decode(&bytes) {
                            link.targets.send_replace(Some(Target { client_id: client_id.to_owned(), frame }));
                        }
                        true
                    }
                    Some(Ok(Message::Text(text))) => match control_command(&text) {
                        Some(acquire) => {
                            let answer = request_control(link, client_id, acquire).await;
                            let reply = json!({ "active_client": answer.active_client, "refused": answer.refused }).to_string();
                            send(socket, Message::Text(reply.into())).await
                        }
                        None => true,
                    },
                    Some(Ok(_)) => true,
                    _ => return,
                };
                last_heard = Instant::now();
                goes_on
            }
            // Frames hold no names: a client with the old order would move the wrong joints.
            Ok(()) = joints.changed() => {
                let had_order = std::mem::replace(&mut knows_joints, true);
                !had_order
            }
            Ok(()) = description.changed() => {
                let notice = json!({ "description": "changed" }).to_string();
                send(socket, Message::Text(notice.into())).await
            }
            state = states.recv() => match state {
                Ok(state) => send(socket, Message::Binary(state.encode().into())).await,
                Err(RecvError::Lagged(_)) => true,
                Err(RecvError::Closed) => false,
            },
            _ = pings.tick() => {
                last_heard.elapsed() < LONGEST_SILENCE
                    && send(socket, Message::Ping(Default::default())).await
            }
        };
        if !goes_on {
            return;
        }
    }
}

async fn send(socket: &mut WebSocket, message: Message) -> bool {
    matches!(
        timeout(LONGEST_SILENCE, socket.send(message)).await,
        Ok(Ok(()))
    )
}

fn control_command(text: &str) -> Option<bool> {
    match text {
        "acquire" => Some(true),
        "release" => Some(false),
        _ => None,
    }
}

async fn request_control(link: &RobotLink, client_id: &str, acquire: bool) -> ControlReply {
    let (reply, answer) = oneshot::channel();
    let request = Request::Control {
        client_id: client_id.to_owned(),
        acquire,
        reply,
    };
    let unanswered = || ControlReply {
        active_client: String::new(),
        refused: NO_ROBOT.into(),
    };
    if link.requests.send(request).is_err() {
        return unanswered();
    }
    answer.await.unwrap_or_else(|_| unanswered())
}
