mod support;

use std::time::Duration;

use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, free_port, is_alive, start, Daemon, Workspace};

#[tokio::test]
async fn target_starts_a_oneshot_before_the_services_ordered_after_it() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.prep]
type = "oneshot"
exec = {exit}
before = ["demo.svc"]

[units.svc]
type = "service"
exec = {sleep}

[units.all]
type = "target"
requires = ["demo.prep", "demo.svc"]
"#,
        exit = exec(&["exit", "0"]),
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.all".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.all", ActiveState::Active).await;
    daemon.wait_for("demo.svc", ActiveState::Active).await;
    assert!(
        daemon.first_time("demo.prep", ActiveState::Active)
            < daemon.first_time("demo.svc", ActiveState::Active)
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_failing_required_oneshot_fails_the_target_but_not_its_siblings() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.bad]
type = "oneshot"
exec = {fail}

[units.svc]
type = "service"
exec = {sleep}

[units.all]
type = "target"
requires = ["demo.bad", "demo.svc"]
"#,
        fail = exec(&["exit", "3"]),
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.all".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.all", ActiveState::Failed).await;
    daemon.wait_for("demo.svc", ActiveState::Active).await;
    let Reply::Unit { unit } = daemon
        .client
        .request(Command::Get {
            unit: "demo.bad".into(),
        })
        .await
        .unwrap()
    else {
        panic!("expected a unit");
    };
    assert_eq!(unit.exit_code, Some(3));
    daemon.shutdown().await;
}

#[tokio::test]
async fn ready_probe_keeps_a_service_activating_until_its_port_listens() {
    let port = free_port();
    let workspace = Workspace::with_module(&format!(
        r#"
[units.server]
type = "service"
exec = {listen}
ready = {{ tcp = {port} }}
"#,
        listen = exec(&["listen", &port.to_string()]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.server".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.server", ActiveState::Active).await;
    assert!(std::net::TcpStream::connect(("127.0.0.1", port)).is_ok());
    daemon.shutdown().await;
}

#[tokio::test]
async fn template_instances_expand_the_instance_into_their_dependencies() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units."worker@"]
type = "service"
exec = {sleep}

[units."group@"]
type = "target"
requires = ["demo.worker@%i"]
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.group@left".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@left", ActiveState::Active)
        .await;
    let error = daemon
        .send(Command::Start {
            unit: "demo.worker@".into(),
            args: vec![],
        })
        .await
        .unwrap_err();
    assert!(error.contains("instance"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn stopping_a_required_unit_stops_its_dependents_first() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.base]
type = "service"
exec = {sleep}

[units.top]
type = "service"
exec = {sleep}
requires = ["demo.base"]
after = ["demo.base"]
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.top".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.top", ActiveState::Active).await;
    daemon
        .send(Command::Stop {
            unit: "demo.base".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.base", ActiveState::Inactive).await;
    assert!(
        daemon.first_time("demo.top", ActiveState::Inactive)
            < daemon.first_time("demo.base", ActiveState::Inactive)
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn shutdown_ends_with_targets_ordered_after_each_other() {
    let workspace = Workspace::with_module(
        r#"
[units.left]
type = "target"
after = ["demo.right"]
stop_timeout = 1

[units.right]
type = "target"
after = ["demo.left"]
stop_timeout = 1
"#,
    );
    let mut daemon = Daemon::start(&workspace).await;
    for unit in ["demo.left", "demo.right"] {
        daemon.send(start(unit)).await.unwrap();
        daemon.wait_for(unit, ActiveState::Active).await;
    }
    tokio::time::timeout(Duration::from_secs(20), daemon.shutdown())
        .await
        .expect("lucyd never finished its shutdown");
}

#[tokio::test]
async fn shutdown_kills_services_ordered_after_each_other() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.left]
type = "service"
exec = {stubborn}
after = ["demo.right"]
restart = "always"
stop_timeout = 1

[units.right]
type = "service"
exec = {stubborn}
after = ["demo.left"]
restart = "always"
stop_timeout = 1
"#,
        stubborn = exec(&["ignore-term"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    let mut pids = Vec::new();
    for unit in ["demo.left", "demo.right"] {
        daemon.send(start(unit)).await.unwrap();
        daemon.wait_for(unit, ActiveState::Active).await;
        daemon.wait_for_log(unit, "ready").await;
        pids.push(daemon.detail(unit).await.pid.unwrap());
    }
    tokio::time::timeout(Duration::from_secs(20), daemon.shutdown())
        .await
        .expect("lucyd never finished its shutdown");
    for pid in pids {
        assert!(!is_alive(pid), "process {pid} survived the shutdown");
    }
}
