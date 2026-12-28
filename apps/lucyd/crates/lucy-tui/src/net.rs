use std::net::SocketAddr;
use std::path::PathBuf;
use std::time::Duration;

use anyhow::{bail, Context, Result};
use lucyd_proto::address::daemon_address;
use lucyd_proto::{Client, Command, Event, Reply};
use tokio::sync::mpsc::{unbounded_channel, UnboundedReceiver, UnboundedSender};
use tokio::time::timeout;

use crate::app::Input;
use crate::launch::request_key;

const ANSWER_TIMEOUT: Duration = Duration::from_secs(5);

pub enum Target {
    Fixed(SocketAddr),
    Workspace(Option<PathBuf>),
}

impl Target {
    pub fn address(&self) -> SocketAddr {
        match self {
            Target::Fixed(address) => *address,
            Target::Workspace(workspace) => daemon_address(workspace.as_deref()),
        }
    }
}

pub struct Connection {
    client: Client,
    events: UnboundedReceiver<Event>,
    pub workspace: String,
}

pub async fn connect(address: SocketAddr) -> Result<Connection> {
    timeout(ANSWER_TIMEOUT, greet(address))
        .await
        .with_context(|| format!("lucyd does not answer at {address}"))?
}

async fn greet(address: SocketAddr) -> Result<Connection> {
    let (client, events) = Client::connect(address)
        .await
        .context("lucyd is not running, start it with `pixi run lucyd`")?;
    match client.hello().await? {
        Reply::Hello { workspace, .. } => Ok(Connection {
            client,
            events,
            workspace,
        }),
        other => bail!("unexpected hello reply {other:?}"),
    }
}

pub fn spawn(connection: Connection, inputs: UnboundedSender<Input>) -> UnboundedSender<Command> {
    let (commands, mut receiver) = unbounded_channel();
    for command in [Command::Subscribe, Command::List, Command::Instances] {
        let _ = commands.send(command);
    }
    tokio::spawn(async move {
        let Connection { client, events, .. } = connection;
        session(client, events, &inputs, &mut receiver).await;
        let _ = inputs.send(Input::Disconnected);
    });
    commands
}

async fn session(
    client: Client,
    mut events: UnboundedReceiver<Event>,
    inputs: &UnboundedSender<Input>,
    commands: &mut UnboundedReceiver<Command>,
) {
    let (queue, mut queued) = unbounded_channel();
    let answers = inputs.clone();
    tokio::spawn(async move {
        while let Some(command) = queued.recv().await {
            let asked = request_key(&command);
            if let Some(input) = from_reply(asked, client.request(command).await) {
                let _ = answers.send(input);
            }
        }
    });
    loop {
        tokio::select! {
            event = events.recv() => match event {
                Some(event) => {
                    let _ = inputs.send(from_event(event));
                }
                None => return,
            },
            command = commands.recv() => match command {
                Some(command) => {
                    let _ = queue.send(command);
                }
                None => return,
            },
        }
    }
}

fn from_event(event: Event) -> Input {
    match event {
        Event::State {
            unit, state, job, ..
        } => Input::State { unit, state, job },
        Event::Reloaded => Input::Reloaded,
        Event::ShuttingDown => Input::Failed("lucyd is shutting down".into()),
    }
}

fn from_reply(asked: Option<String>, reply: Result<Reply>) -> Option<Input> {
    match reply {
        Ok(Reply::Modules { modules }) => Some(Input::Modules(modules)),
        Ok(Reply::Unit { unit }) => Some(Input::Detail(unit)),
        Ok(Reply::Tree { root }) => Some(Input::Tree(root)),
        Ok(Reply::Instances { instances }) => Some(Input::Instances(instances)),
        Ok(Reply::Started { unit }) => asked.map(|asked| Input::Started { asked, unit }),
        Ok(Reply::Hello { .. } | Reply::Done) => None,
        Err(error) => Some(Input::Failed(error.to_string())),
    }
}

#[cfg(test)]
mod tests {
    use lucyd_proto::{DaemonPhase, ServerMessage, PROTO_VERSION};
    use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
    use tokio::net::TcpListener;

    use super::*;

    async fn listener() -> (TcpListener, SocketAddr) {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let address = listener.local_addr().unwrap();
        (listener, address)
    }

    async fn refusal(address: SocketAddr) -> String {
        let error = connect(address).await.err().expect("lucyd must be refused");
        format!("{error:#}")
    }

    #[tokio::test]
    async fn without_lucyd_the_error_says_how_to_start_it() {
        let (listener, address) = listener().await;
        drop(listener);
        let error = refusal(address).await;
        assert!(error.contains("pixi run lucyd"), "{error}");
        assert!(error.contains(&address.to_string()), "{error}");
    }

    #[tokio::test(start_paused = true)]
    async fn a_port_that_never_answers_is_refused() {
        let (_listener, address) = listener().await;
        let error = refusal(address).await;
        assert!(error.contains("does not answer"), "{error}");
    }

    #[tokio::test]
    async fn a_session_lists_the_units_then_reports_the_death_of_lucyd() {
        let (listener, address) = listener().await;
        let daemon = tokio::spawn(async move {
            let (stream, _) = listener.accept().await.unwrap();
            let (read, mut write) = stream.into_split();
            let mut lines = BufReader::new(read).lines();
            lines.next_line().await.unwrap();
            let hello = Reply::Hello {
                daemon_version: "0.1.0".into(),
                proto: PROTO_VERSION,
                workspace: "/ws".into(),
                phase: DaemonPhase::Running,
            };
            let answer = ServerMessage::Response {
                id: 1,
                reply: Some(hello),
                error: None,
            };
            let line = serde_json::to_string(&answer).unwrap() + "\n";
            write.write_all(line.as_bytes()).await.unwrap();
            lines.next_line().await.unwrap().unwrap()
        });
        let connection = connect(address).await.unwrap();
        assert_eq!(connection.workspace, "/ws");
        let (inputs, mut received) = unbounded_channel();
        let _commands = spawn(connection, inputs);
        assert!(daemon.await.unwrap().contains("subscribe"));
        while received.recv().await.expect("the loss is reported") != Input::Disconnected {}
    }
}
