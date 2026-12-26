use std::net::SocketAddr;
use std::path::PathBuf;
use std::time::Duration;

use lucyd_proto::address::daemon_address;
use lucyd_proto::{Client, Command, Event, Reply};
use tokio::sync::mpsc::{unbounded_channel, UnboundedReceiver, UnboundedSender};

use crate::app::Input;
use crate::launch::request_key;

const RETRY: Duration = Duration::from_secs(1);

pub enum Target {
    Fixed(SocketAddr),
    Workspace(Option<PathBuf>),
}

impl Target {
    fn address(&self) -> SocketAddr {
        match self {
            Target::Fixed(address) => *address,
            Target::Workspace(workspace) => daemon_address(workspace.as_deref()),
        }
    }
}

pub fn spawn(target: Target, inputs: UnboundedSender<Input>) -> UnboundedSender<Command> {
    let (commands, receiver) = unbounded_channel();
    tokio::spawn(run(target, inputs, receiver));
    commands
}

async fn run(
    target: Target,
    inputs: UnboundedSender<Input>,
    mut commands: UnboundedReceiver<Command>,
) {
    loop {
        let address = target.address();
        let _ = inputs.send(Input::Connecting { address });
        if let Ok((client, events)) = Client::connect(address).await {
            if let Ok(Reply::Hello {
                daemon_version,
                workspace,
                ..
            }) = client.hello().await
            {
                let _ = inputs.send(Input::Connected {
                    address,
                    version: daemon_version,
                    workspace,
                });
                session(client, events, &inputs, &mut commands).await;
                let _ = inputs.send(Input::Disconnected);
            }
        }
        while commands.try_recv().is_ok() {}
        tokio::time::sleep(RETRY).await;
        if inputs.is_closed() {
            return;
        }
    }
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

fn from_reply(asked: Option<String>, reply: anyhow::Result<Reply>) -> Option<Input> {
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
