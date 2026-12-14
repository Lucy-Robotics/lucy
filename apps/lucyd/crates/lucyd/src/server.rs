use lucyd_proto::{Command, Event, Request, ServerMessage};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::net::{TcpListener, TcpStream};
use tokio::sync::broadcast::error::RecvError;
use tokio::sync::{broadcast, mpsc};

use crate::engine::EngineHandle;

pub async fn serve(listener: TcpListener, engine: EngineHandle) {
    loop {
        match listener.accept().await {
            Ok((stream, peer)) => {
                tracing::debug!("client connected from {peer}");
                tokio::spawn(connection(stream, engine.clone()));
            }
            Err(error) => tracing::warn!("accept failed: {error}"),
        }
    }
}

async fn connection(stream: TcpStream, engine: EngineHandle) {
    let _ = stream.set_nodelay(true);
    let (read, mut write) = stream.into_split();
    let (outgoing, mut queue) = mpsc::unbounded_channel::<ServerMessage>();
    let writer = tokio::spawn(async move {
        while let Some(message) = queue.recv().await {
            let Ok(mut line) = serde_json::to_string(&message) else {
                continue;
            };
            line.push('\n');
            if write.write_all(line.as_bytes()).await.is_err() {
                return;
            }
        }
    });
    let mut lines = BufReader::new(read).lines();
    let mut subscribed = false;
    while let Ok(Some(line)) = lines.next_line().await {
        let request = match serde_json::from_str::<Request>(&line) {
            Ok(request) => request,
            Err(error) => {
                let _ = outgoing.send(ServerMessage::response(
                    0,
                    Err(format!("bad request: {error}")),
                ));
                continue;
            }
        };
        if matches!(request.command, Command::Subscribe) && !subscribed {
            subscribed = true;
            tokio::spawn(forward_events(engine.subscribe(), outgoing.clone()));
        }
        let answer = engine.submit(request.command);
        let outgoing = outgoing.clone();
        tokio::spawn(async move {
            let _ = outgoing.send(ServerMessage::response(request.id, answer.await));
        });
    }
    drop(outgoing);
    let _ = writer.await;
}

async fn forward_events(
    mut events: broadcast::Receiver<Event>,
    outgoing: mpsc::UnboundedSender<ServerMessage>,
) {
    loop {
        match events.recv().await {
            Ok(event) => {
                if outgoing.send(ServerMessage::Event { event }).is_err() {
                    return;
                }
            }
            Err(RecvError::Lagged(_)) => continue,
            Err(RecvError::Closed) => return,
        }
    }
}
