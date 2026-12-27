mod support;

use lucyd_proto::address::ws_address_file;
use lucyd_proto::{ActiveState, Command, DaemonPhase, Event, Reply, ServerMessage, PROTO_VERSION};
use support::{exec, Daemon, Workspace, WsClient};

#[tokio::test]
async fn list_subscribe_and_start_work_over_the_websocket() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.svc]
type = "service"
exec = {sleep}
"#,
        sleep = exec(&["sleep"]),
    ));
    let daemon = Daemon::start(&workspace).await;
    let mut ws = WsClient::connect(daemon.ws_address).await.unwrap();

    let hello = ws
        .request(Command::Hello {
            proto: PROTO_VERSION,
        })
        .await
        .unwrap();
    let Reply::Hello { proto, phase, .. } = hello else {
        panic!("expected a hello reply, got {hello:?}");
    };
    assert_eq!(proto, PROTO_VERSION);
    assert_eq!(phase, DaemonPhase::Running);

    let list = ws.request(Command::List).await.unwrap();
    let Reply::Modules { modules } = list else {
        panic!("expected modules, got {list:?}");
    };
    assert!(
        modules
            .iter()
            .any(|m| m.id == "demo" && m.units.iter().any(|u| u.name == "demo.svc")),
        "demo.svc missing from {modules:?}"
    );

    ws.request(Command::Subscribe).await.unwrap();
    ws.request(Command::Start {
        unit: "demo.svc".into(),
        args: vec![],
    })
    .await
    .unwrap();
    ws.wait_for_event(|event| {
        matches!(event, Event::State { unit, state, .. } if unit == "demo.svc" && *state == ActiveState::Active)
    })
    .await;

    let detail = ws
        .request(Command::Get {
            unit: "demo.svc".into(),
        })
        .await
        .unwrap();
    let Reply::Unit { unit } = detail else {
        panic!("expected a unit detail, got {detail:?}");
    };
    assert!(unit.pid.is_some(), "a running unit has a pid: {unit:?}");

    daemon.shutdown().await;
}

#[tokio::test]
async fn shutdown_is_refused_over_the_websocket_but_the_daemon_keeps_answering() {
    let workspace = Workspace::with_module("");
    let daemon = Daemon::start(&workspace).await;
    let mut ws = WsClient::connect(daemon.ws_address).await.unwrap();

    let error = ws.request(Command::Shutdown).await.unwrap_err();
    assert!(
        error.contains("`shutdown` is not allowed"),
        "unexpected error: {error}"
    );

    let list = ws.request(Command::List).await.unwrap();
    assert!(matches!(list, Reply::Modules { .. }));

    // The TCP transport keeps the full policy.
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_foreign_origin_is_rejected_and_a_local_one_accepted() {
    let workspace = Workspace::with_module("");
    let daemon = Daemon::start(&workspace).await;

    let rejected =
        WsClient::connect_with_origin(daemon.ws_address, Some("http://evil.example.com")).await;
    assert!(rejected.is_err(), "a foreign origin must not handshake");

    let mut accepted =
        WsClient::connect_with_origin(daemon.ws_address, Some("http://localhost:4004"))
            .await
            .unwrap();
    let hello = accepted
        .request(Command::Hello {
            proto: PROTO_VERSION,
        })
        .await
        .unwrap();
    assert!(matches!(hello, Reply::Hello { .. }));

    daemon.shutdown().await;
}

#[tokio::test]
async fn a_handshake_without_an_origin_is_rejected() {
    let workspace = Workspace::with_module("");
    let daemon = Daemon::start(&workspace).await;

    WsClient::connect_with_origin(daemon.ws_address, Some("http://localhost:4004"))
        .await
        .expect("a loopback Origin handshakes");
    let rejected = WsClient::connect_with_origin(daemon.ws_address, None)
        .await
        .err()
        .expect("no Origin means not a browser: refuse");
    assert!(rejected.contains("403"), "expected a 403, got: {rejected}");

    daemon.shutdown().await;
}

#[tokio::test]
async fn a_malformed_frame_gets_an_error_response_with_id_zero() {
    let workspace = Workspace::with_module("");
    let daemon = Daemon::start(&workspace).await;
    let mut ws = WsClient::connect(daemon.ws_address).await.unwrap();

    ws.send_text("this is not json").await.unwrap();
    match ws.recv().await.unwrap() {
        ServerMessage::Response {
            id: 0,
            reply: None,
            error: Some(error),
        } => assert!(error.contains("bad request"), "unexpected error: {error}"),
        other => panic!("expected an error response, got {other:?}"),
    }

    daemon.shutdown().await;
}

#[tokio::test]
async fn a_restarted_daemon_rewrites_its_websocket_address_file() {
    let workspace = Workspace::with_module("");

    let first = Daemon::start(&workspace).await;
    assert!(ws_address_file(workspace.path()).exists());
    first.shutdown().await;
    assert!(
        !ws_address_file(workspace.path()).exists(),
        "lucyd.ws must be removed when the daemon stops"
    );

    let second = Daemon::start(&workspace).await;
    assert!(ws_address_file(workspace.path()).exists());
    let mut ws = WsClient::connect(second.ws_address).await.unwrap();
    let hello = ws
        .request(Command::Hello {
            proto: PROTO_VERSION,
        })
        .await
        .unwrap();
    assert!(matches!(hello, Reply::Hello { .. }));

    second.shutdown().await;
}

#[tokio::test]
async fn a_silent_connection_does_not_block_other_websocket_clients() {
    let workspace = Workspace::with_module("");
    let daemon = Daemon::start(&workspace).await;
    // Connects but never sends the HTTP upgrade.
    let _silent = tokio::net::TcpStream::connect(daemon.ws_address)
        .await
        .unwrap();

    // Must stay below HANDSHAKE_TIMEOUT (5 s) to catch one-at-a-time handshakes.
    let reply = tokio::time::timeout(std::time::Duration::from_secs(2), async {
        let mut ws = WsClient::connect(daemon.ws_address).await.unwrap();
        ws.request(Command::Hello {
            proto: PROTO_VERSION,
        })
        .await
        .unwrap()
    })
    .await
    .expect("a silent connection blocked the handshake of another client");
    assert!(matches!(reply, Reply::Hello { .. }), "got {reply:?}");

    daemon.shutdown().await;
}
