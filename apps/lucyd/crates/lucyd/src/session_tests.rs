// `impl Future + Send` instead of `async fn` so the session can `tokio::spawn`.
#![allow(clippy::manual_async_fn)]

use std::path::Path;
use std::time::Duration;

use lucyd_proto::{Command, Reply, Request, ServerMessage};
use tokio::sync::{mpsc, watch};

use super::{run, CommandPolicy};
use crate::engine;
use crate::registry::Registry;
use crate::transport::{Connection, MessageReader, MessageWriter};

struct FakeConnection {
    incoming: mpsc::UnboundedReceiver<Result<Request, String>>,
    outgoing: mpsc::UnboundedSender<ServerMessage>,
    /// How long each write takes, to keep answers queued.
    write_delay: Duration,
}

struct FakeReader(mpsc::UnboundedReceiver<Result<Request, String>>);
struct FakeWriter(mpsc::UnboundedSender<ServerMessage>, Duration);

impl Connection for FakeConnection {
    type Reader = FakeReader;
    type Writer = FakeWriter;

    fn split(self) -> (Self::Reader, Self::Writer) {
        (
            FakeReader(self.incoming),
            FakeWriter(self.outgoing, self.write_delay),
        )
    }
}

impl MessageReader for FakeReader {
    fn recv(
        &mut self,
    ) -> impl std::future::Future<Output = Option<Result<Request, String>>> + Send {
        async move { self.0.recv().await }
    }
}

impl MessageWriter for FakeWriter {
    fn send(
        &mut self,
        message: &ServerMessage,
    ) -> impl std::future::Future<Output = Result<(), String>> + Send {
        async move {
            tokio::time::sleep(self.1).await;
            self.0.send(message.clone()).map_err(|_| "peer gone".into())
        }
    }
}

struct Session {
    to_session: mpsc::UnboundedSender<Result<Request, String>>,
    from_session: mpsc::UnboundedReceiver<ServerMessage>,
    /// Dropping the sender stops the session.
    _stop: watch::Sender<bool>,
}

fn start_session(policy: CommandPolicy) -> Session {
    start_session_with(Registry::new(Path::new("/nowhere"), vec![]), policy)
}

fn start_session_with(registry: Registry, policy: CommandPolicy) -> Session {
    let (to_session, incoming) = mpsc::unbounded_channel();
    let (outgoing, from_session) = mpsc::unbounded_channel();
    let connection = FakeConnection {
        incoming,
        outgoing,
        write_delay: Duration::ZERO,
    };
    let (engine, engine_task) = engine::spawn(registry).unwrap();
    let (stop, stopped) = watch::channel(false);
    tokio::spawn(async move {
        run(connection, engine, policy, stopped).await;
        engine_task.abort();
    });
    Session {
        to_session,
        from_session,
        _stop: stop,
    }
}

impl Session {
    fn send(&self, id: u64, command: Command) {
        self.to_session.send(Ok(Request { id, command })).unwrap();
    }

    async fn recv(&mut self) -> ServerMessage {
        tokio::time::timeout(Duration::from_secs(5), self.from_session.recv())
            .await
            .expect("the session answered in time")
            .expect("the session is still running")
    }

    async fn recv_response(&mut self, id: u64) -> (Option<Reply>, Option<String>) {
        match self.recv().await {
            ServerMessage::Response {
                id: got,
                reply,
                error,
            } => {
                assert_eq!(got, id);
                (reply, error)
            }
            other => panic!("expected a response for {id}, got {other:?}"),
        }
    }
}

#[test]
fn the_full_policy_allows_every_command() {
    for command in [
        Command::Shutdown,
        Command::Reload,
        Command::Start {
            unit: "m.u".into(),
            args: vec![],
        },
    ] {
        assert!(CommandPolicy::Full.allows(&command));
    }
}

#[test]
fn the_public_policy_only_looks_and_switches_the_emulated_robot() {
    let start = |unit: &str| Command::Start {
        unit: unit.into(),
        args: vec!["so_arm101_urdf".into()],
    };
    let stop = |unit: &str| Command::Stop { unit: unit.into() };
    for command in [
        Command::Hello { proto: 2 },
        Command::List,
        Command::Subscribe,
        Command::Instances,
        start("lucy.emulator@"),
        stop("lucy.emulator@so_arm101_urdf"),
    ] {
        assert!(CommandPolicy::Public.allows(&command), "{command:?}");
    }
    let unit = String::from("lucy.emulator@so_arm101_urdf");
    for command in [
        start("lucy.change@"),
        start("lucy.hardware@"),
        start("lucy.simulation@"),
        start("lucy.emulator"),
        stop("control_panel.dev"),
        Command::Get { unit: unit.clone() },
        Command::Tree { unit: unit.clone() },
        Command::Restart { unit },
        Command::Reload,
        Command::Shutdown,
    ] {
        assert!(!CommandPolicy::Public.allows(&command), "{command:?}");
    }
}

#[tokio::test]
async fn a_session_answers_subscribe_and_list() {
    let mut session = start_session(CommandPolicy::Full);
    session.send(1, Command::Subscribe);
    let (reply, error) = session.recv_response(1).await;
    assert_eq!(error, None);
    assert_eq!(reply, Some(Reply::Done));

    session.send(2, Command::List);
    let (reply, error) = session.recv_response(2).await;
    assert_eq!(error, None);
    assert_eq!(reply, Some(Reply::Modules { modules: vec![] }));
}

#[tokio::test]
async fn a_malformed_request_gets_an_error_response_with_id_zero() {
    let mut session = start_session(CommandPolicy::Full);
    session
        .to_session
        .send(Err("expected value".to_string()))
        .unwrap();
    let (reply, error) = session.recv_response(0).await;
    assert_eq!(reply, None);
    assert!(error.is_some_and(|e| e.contains("bad request: expected value")));
}

#[tokio::test]
async fn the_public_policy_refuses_shutdown_but_keeps_answering() {
    let mut session = start_session(CommandPolicy::Public);
    session.send(1, Command::Shutdown);
    let (reply, error) = session.recv_response(1).await;
    assert_eq!(reply, None);
    let message = error.unwrap_or_default();
    assert!(
        message.contains("`shutdown` is not allowed"),
        "unexpected error: {message}"
    );

    session.send(2, Command::List);
    let (reply, error) = session.recv_response(2).await;
    assert_eq!(error, None);
    assert_eq!(reply, Some(Reply::Modules { modules: vec![] }));
}

#[tokio::test]
async fn a_stopped_session_sends_the_shutdown_answer_before_returning() {
    let (to_session, incoming) = mpsc::unbounded_channel();
    let (outgoing, mut from_session) = mpsc::unbounded_channel();
    let connection = FakeConnection {
        incoming,
        outgoing,
        write_delay: Duration::from_millis(200),
    };
    let (engine, engine_task) =
        engine::spawn(Registry::new(Path::new("/nowhere"), vec![])).unwrap();
    let (stop, stopped) = watch::channel(false);
    let session = tokio::spawn(run(connection, engine, CommandPolicy::Full, stopped));
    to_session
        .send(Ok(Request {
            id: 7,
            command: Command::Shutdown,
        }))
        .unwrap();
    engine_task.await.unwrap();
    // The daemon stops the sessions once the engine is gone, then exits as
    // soon as they return: the answer must already be out by then.
    stop.send(true).unwrap();
    tokio::time::timeout(Duration::from_secs(5), session)
        .await
        .expect("the session returned once stopped")
        .unwrap();
    match from_session.try_recv() {
        Ok(ServerMessage::Response {
            id: 7,
            reply,
            error,
            ..
        }) => {
            assert_eq!(error, None);
            assert_eq!(reply, Some(Reply::Done));
        }
        other => panic!("expected the shutdown answer, got {other:?}"),
    }
}

#[tokio::test(flavor = "multi_thread", worker_threads = 1)]
async fn a_list_is_sent_before_the_events_that_outdate_it() {
    let workspace = tempfile::tempdir().unwrap();
    let catalog = r#"{"modules":[{"id":"demo","module_type":"core","path":"demo"}]}"#;
    for (folder, file, content) in [
        ("installer", "modules.json", catalog),
        ("demo", "module.toml", "[units.group]\ntype = \"target\""),
    ] {
        let folder = workspace.path().join(folder);
        std::fs::create_dir(&folder).unwrap();
        std::fs::write(folder.join(file), content).unwrap();
    }
    let registry = Registry::load(workspace.path()).unwrap();
    let mut session = start_session_with(registry, CommandPolicy::Full);
    session.send(1, Command::Subscribe);
    session.recv_response(1).await;

    session.send(2, Command::List);
    let unit = "demo.group".to_string();
    session.send(3, Command::Start { unit, args: vec![] });
    let (reply, _) = session.recv_response(2).await;
    assert!(matches!(reply, Some(Reply::Modules { .. })), "{reply:?}");
}
