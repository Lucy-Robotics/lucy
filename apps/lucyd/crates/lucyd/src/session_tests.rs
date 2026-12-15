// `impl Future + Send` instead of `async fn` so the session can `tokio::spawn`.
#![allow(clippy::manual_async_fn)]

use std::path::Path;
use std::time::Duration;

use lucyd_proto::{Command, Reply, Request, ServerMessage};
use tokio::sync::mpsc;

use super::{run, CommandPolicy};
use crate::engine;
use crate::registry::Registry;
use crate::transport::{Connection, MessageReader, MessageWriter};

struct FakeConnection {
    incoming: mpsc::UnboundedReceiver<Result<Request, String>>,
    outgoing: mpsc::UnboundedSender<ServerMessage>,
}

struct FakeReader(mpsc::UnboundedReceiver<Result<Request, String>>);
struct FakeWriter(mpsc::UnboundedSender<ServerMessage>);

impl Connection for FakeConnection {
    type Reader = FakeReader;
    type Writer = FakeWriter;

    fn split(self) -> (Self::Reader, Self::Writer) {
        (FakeReader(self.incoming), FakeWriter(self.outgoing))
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
        async move { self.0.send(message.clone()).map_err(|_| "peer gone".into()) }
    }
}

struct Session {
    to_session: mpsc::UnboundedSender<Result<Request, String>>,
    from_session: mpsc::UnboundedReceiver<ServerMessage>,
}

fn start_session(policy: CommandPolicy) -> Session {
    let (to_session, incoming) = mpsc::unbounded_channel();
    let (outgoing, from_session) = mpsc::unbounded_channel();
    let connection = FakeConnection { incoming, outgoing };
    let (engine, engine_task) = engine::spawn(Registry::new(Path::new("/nowhere"), vec![]));
    tokio::spawn(async move {
        run(connection, engine, policy).await;
        engine_task.abort();
    });
    Session {
        to_session,
        from_session,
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
            arg: None,
        },
    ] {
        assert!(CommandPolicy::Full.allows(&command));
    }
}

#[test]
fn the_restricted_policy_refuses_shutdown_only() {
    assert!(!CommandPolicy::Restricted.allows(&Command::Shutdown));
    assert!(CommandPolicy::Restricted.allows(&Command::Reload));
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
async fn the_restricted_policy_refuses_shutdown_but_keeps_answering() {
    let mut session = start_session(CommandPolicy::Restricted);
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
