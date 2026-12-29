//! One client session, independent of the transport. A session answers
//! requests through the engine and forwards events to subscribers.

use lucyd_proto::{Command, Event, ServerMessage};
use tokio::sync::broadcast::error::RecvError;
use tokio::sync::{broadcast, mpsc, watch};

use crate::engine::EngineHandle;
use crate::transport::{Connection, MessageReader, MessageWriter};

/// Which commands a transport accepts.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CommandPolicy {
    /// Every command, for the clients of this computer.
    Full,
    /// Look, and switch the emulated robot: for the visitors of a public website.
    Public,
}

/// The only unit a public visitor starts and stops: a robot without hardware.
const PUBLIC_TEMPLATE: &str = "lucy.emulator@";

impl CommandPolicy {
    pub fn allows(&self, command: &Command) -> bool {
        match self {
            CommandPolicy::Full => true,
            CommandPolicy::Public => match command {
                Command::Hello { .. } | Command::List | Command::Subscribe | Command::Instances => {
                    true
                }
                Command::Start { unit, .. } | Command::Stop { unit } => {
                    unit.starts_with(PUBLIC_TEMPLATE)
                }
                Command::Get { .. }
                | Command::Tree { .. }
                | Command::Restart { .. }
                | Command::Reload
                | Command::Shutdown => false,
            },
        }
    }

    fn refusal(&self, command: &Command) -> String {
        format!(
            "`{}` is not allowed on this transport",
            command_name(command)
        )
    }
}

fn command_name(command: &Command) -> &'static str {
    match command {
        Command::Hello { .. } => "hello",
        Command::List => "list",
        Command::Get { .. } => "get",
        Command::Tree { .. } => "tree",
        Command::Start { .. } => "start",
        Command::Stop { .. } => "stop",
        Command::Restart { .. } => "restart",
        Command::Reload => "reload",
        Command::Subscribe => "subscribe",
        Command::Instances => "instances",
        Command::Shutdown => "shutdown",
    }
}

/// Run one session until the peer disconnects or `stop` turns true, then send
/// the answers still owed.
pub async fn run<C: Connection>(
    connection: C,
    engine: EngineHandle,
    policy: CommandPolicy,
    mut stop: watch::Receiver<bool>,
) {
    let (mut reader, mut writer) = connection.split();
    let (outgoing, mut queue) = mpsc::unbounded_channel::<ServerMessage>();
    let writer_task = tokio::spawn(async move {
        while let Some(message) = queue.recv().await {
            if writer.send(&message).await.is_err() {
                return;
            }
        }
    });
    let mut subscribed = false;
    let mut speaks_lucyd = false;
    loop {
        let message = tokio::select! {
            message = reader.recv() => message,
            _ = stop.wait_for(|stopped| *stopped) => break,
        };
        let Some(message) = message else { break };
        let request = match message {
            Ok(request) => request,
            Err(error) => {
                let _ = outgoing.send(ServerMessage::response(
                    0,
                    Err(format!("bad request: {error}")),
                ));
                // A web page can POST to the TCP port: its headers come first, commands may follow.
                if !speaks_lucyd {
                    break;
                }
                continue;
            }
        };
        speaks_lucyd = true;
        if !policy.allows(&request.command) {
            let _ = outgoing.send(ServerMessage::response(
                request.id,
                Err(policy.refusal(&request.command)),
            ));
            continue;
        }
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
    let _ = writer_task.await;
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

#[cfg(test)]
#[path = "session_tests.rs"]
mod tests;
