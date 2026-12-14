use lucyd_proto::{Command, Event, Request, ServerMessage};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::net::{TcpListener, TcpStream};
use tokio::sync::broadcast::error::RecvError;
use tokio::sync::{broadcast, mpsc, watch};
use tokio::task::JoinSet;

use crate::engine::EngineHandle;

/// Accept connections until `stop` turns true, then wait for every session to
/// flush the answers it still owes.
pub async fn serve(listener: TcpListener, engine: EngineHandle, mut stop: watch::Receiver<bool>) {
    let mut sessions = JoinSet::new();
    let session_stop = stop.clone();
    loop {
        tokio::select! {
            accepted = listener.accept() => match accepted {
                Ok((stream, peer)) => {
                    tracing::debug!("client connected from {peer}");
                    sessions.spawn(connection(stream, engine.clone(), session_stop.clone()));
                }
                Err(error) => tracing::warn!("accept failed: {error}"),
            },
            Some(_) = sessions.join_next() => {}
            _ = stop.wait_for(|stopped| *stopped) => break,
        }
    }
    while sessions.join_next().await.is_some() {}
}

async fn connection(stream: TcpStream, engine: EngineHandle, mut stop: watch::Receiver<bool>) {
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
    loop {
        let line = tokio::select! {
            line = lines.next_line() => line,
            _ = stop.wait_for(|stopped| *stopped) => break,
        };
        let Ok(Some(line)) = line else { break };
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
            tokio::spawn(forward_events(
                engine.subscribe(),
                outgoing.clone(),
                stop.clone(),
            ));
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
    mut stop: watch::Receiver<bool>,
) {
    loop {
        // `stop` only turns true once the engine is gone, so every event it
        // sent is already queued: biased forwards them all before stopping.
        let received = tokio::select! {
            biased;
            received = events.recv() => received,
            _ = stop.wait_for(|stopped| *stopped) => return,
        };
        match received {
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
