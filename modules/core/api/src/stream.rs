use std::sync::atomic::{AtomicU32, Ordering};

use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::{Query, State};
use axum::http::HeaderMap;
use axum::response::Response;
use serde::Deserialize;
use serde_json::json;
use tokio::sync::broadcast::error::RecvError;
use tokio::sync::oneshot;

use crate::frame::JointFrame;
use crate::journal::Caller;
use crate::robot::{ControlReply, DelegationRequest, Request, RobotLink, Target};

static NEXT_CLIENT: AtomicU32 = AtomicU32::new(1);
const NO_ROBOT: &str = "the robot link is not running";

#[derive(Deserialize)]
pub struct ClientQuery {
    #[serde(default)]
    client_id: String,
}

pub async fn robot_stream(
    ws: WebSocketUpgrade,
    State(link): State<RobotLink>,
    Query(query): Query<ClientQuery>,
    headers: HeaderMap,
) -> Response {
    let client_id = match query.client_id.is_empty() {
        true => format!("lucy_api_{}", NEXT_CLIENT.fetch_add(1, Ordering::Relaxed)),
        false => query.client_id,
    };
    let caller = Caller::new(&client_id, &headers);
    ws.on_upgrade(move |socket| serve(socket, link, caller))
}

async fn serve(mut socket: WebSocket, link: RobotLink, caller: Caller) {
    let client_id = caller.client.clone();
    link.socket_opened(&client_id);
    let hello = json!({ "client_id": client_id }).to_string();
    if socket.send(Message::Text(hello.into())).await.is_ok() {
        relay(&mut socket, &link, &caller).await;
    }
    if !link.socket_closed(&client_id) {
        return;
    }
    let _ = request_delegation(&link, &client_id, None).await;
    let _ = link.requests.send(Request::Goodbye(client_id));
}

async fn relay(socket: &mut WebSocket, link: &RobotLink, caller: &Caller) {
    let client_id = caller.client.as_str();
    let mut states = link.states.subscribe();
    let mut description = link.description.subscribe();
    if !description.borrow().is_empty() {
        description.mark_changed();
    }
    loop {
        tokio::select! {
            incoming = socket.recv() => match incoming {
                Some(Ok(Message::Binary(bytes))) => {
                    if let Ok(frame) = JointFrame::decode(&bytes)
                        && !link.is_delegating(client_id)
                    {
                        link.targets.send_replace(Some(Target { client_id: client_id.to_owned(), frame }));
                    }
                }
                Some(Ok(Message::Text(text))) => {
                    let reply = match command(&text) {
                        Some(Command::Control(acquire)) => {
                            let answer = request_control(link, client_id, acquire).await;
                            let action = if acquire { "acquire" } else { "release" };
                            link.journal.record(caller, action, "", &answer.refused);
                            json!({ "active_client": answer.active_client, "refused": answer.refused })
                        }
                        Some(Command::Delegate(name)) => {
                            let refused = request_delegation(link, client_id, name.clone()).await;
                            if let Some(name) = &name {
                                link.journal.record(caller, "delegate", name, &refused);
                            }
                            let delegate = if refused.is_empty() { name.unwrap_or_default() } else { String::new() };
                            json!({ "delegate": delegate, "refused": refused })
                        }
                        None => continue,
                    };
                    if socket.send(Message::Text(reply.to_string().into())).await.is_err() {
                        return;
                    }
                }
                Some(Ok(_)) => {}
                _ => return,
            },
            Ok(()) = description.changed() => {
                let notice = json!({ "description": "changed" }).to_string();
                if socket.send(Message::Text(notice.into())).await.is_err() {
                    return;
                }
            }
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

enum Command {
    Control(bool),
    Delegate(Option<String>),
}

fn command(text: &str) -> Option<Command> {
    match text {
        "acquire" => Some(Command::Control(true)),
        "release" => Some(Command::Control(false)),
        "undelegate" => Some(Command::Delegate(None)),
        _ => text
            .strip_prefix("delegate ")
            .map(|name| Command::Delegate(Some(name.trim().to_owned()))),
    }
}

async fn request_delegation(link: &RobotLink, client_id: &str, name: Option<String>) -> String {
    let (reply, answer) = oneshot::channel();
    let request = DelegationRequest {
        client_id: client_id.to_owned(),
        name,
        reply,
    };
    if link.delegations.send(request).is_err() {
        return NO_ROBOT.into();
    }
    answer.await.unwrap_or_else(|_| NO_ROBOT.into())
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
