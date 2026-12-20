mod support;

use lucyd_proto::address::{address_file, ws_address_file};
use lucyd_proto::{ActiveState, Command};
use support::{exec, Daemon, Workspace};

// The port range is global: serialize these tests so they do not race on it.
static PORT_LOCK: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

fn port_workspace() -> Workspace {
    Workspace::with_module(&format!(
        r#"
[units."listener@"]
type = "service"
exec = {listen}
ready = {{ tcp = "%p", timeout = 5 }}

[units."listener@".resources]
tcp_ports = 1

[units."serial@"]
type = "service"
exec = {sleep}

[units."serial@".resources]
exclusive = ["/dev/ttyUSB0"]
"#,
        listen = exec(&["listen", "%p"]),
        sleep = exec(&["sleep"]),
    ))
}

#[tokio::test]
async fn allocated_port_expands_as_percent_p_and_serves_ready() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.listener@one".into(),
            arg: None,
        })
        .await
        .unwrap();
    // ready = { tcp = "%p" } only passes once the process listens on the
    // allocated port, so Active proves %p expanded to a real port.
    daemon
        .wait_for("demo.listener@one", ActiveState::Active)
        .await;
    let exec = daemon.detail("demo.listener@one").await.exec;
    let port: u16 = exec[2].parse().expect("exec[2] is the port");
    assert!((21000..=21999).contains(&port), "port {port} out of range");

    // A second instance gets a different port.
    daemon
        .send(Command::Start {
            unit: "demo.listener@two".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@two", ActiveState::Active)
        .await;
    let exec = daemon.detail("demo.listener@two").await.exec;
    let other: u16 = exec[2].parse().unwrap();
    assert_ne!(port, other, "two instances must not share a port");

    // Stopping one instance frees its port for a third.
    daemon
        .send(Command::Stop {
            unit: "demo.listener@one".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@one", ActiveState::Inactive)
        .await;
    daemon
        .send(Command::Start {
            unit: "demo.listener@three".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@three", ActiveState::Active)
        .await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn exclusive_resource_conflict_between_instances_is_refused() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.serial@a".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon.wait_for("demo.serial@a", ActiveState::Active).await;

    // demo.serial@ declares the fixed exclusive resource /dev/ttyUSB0.
    let error = daemon
        .send(Command::Start {
            unit: "demo.serial@b".into(),
            arg: None,
        })
        .await
        .unwrap_err();
    assert!(error.contains("already held by instance `a`"), "{error}");

    // After `a` stops, the resource is free again.
    daemon
        .send(Command::Stop {
            unit: "demo.serial@a".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.serial@a", ActiveState::Inactive)
        .await;
    daemon
        .send(Command::Start {
            unit: "demo.serial@b".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon.wait_for("demo.serial@b", ActiveState::Active).await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn crash_restart_relaunches_the_instance_with_its_argument_and_port() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."worker@"]
type = "service"
exec = {worker}
ready = {{ tcp = "%p", timeout = 5 }}

[units."worker@".resources]
tcp_ports = 1
"#,
        worker = exec(&["listen", "%p", "%a"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.worker@arm".into(),
            arg: Some("so_arm101_urdf".into()),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@arm", ActiveState::Active)
        .await;
    let before = daemon.detail("demo.worker@arm").await.exec;
    #[cfg(unix)]
    let daemon_pid = daemon.pid();

    // Crash the daemon (SIGKILL): children survive on unix, the snapshot remains.
    #[cfg(unix)]
    unsafe {
        libc::kill(daemon_pid as i32, libc::SIGKILL);
    }
    drop(daemon);
    #[cfg(unix)]
    assert!(!support::is_alive(daemon_pid), "daemon must be dead");

    // Restart on the same workspace: drop the stale address files first, then the
    // leftovers are reaped and the instance relaunched.
    let _ = std::fs::remove_file(address_file(workspace.path()));
    let _ = std::fs::remove_file(ws_address_file(workspace.path()));
    let mut daemon = Daemon::start(&workspace).await;
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(15);
    loop {
        daemon.drain();
        if daemon.states.get("demo.worker@arm") == Some(&ActiveState::Active) {
            break;
        }
        if std::time::Instant::now() > deadline {
            let detail = daemon.detail("demo.worker@arm").await;
            panic!(
                "never active; state {:?}; logs: {:?}",
                detail.summary.state, detail.logs
            );
        }
        tokio::time::sleep(std::time::Duration::from_millis(50)).await;
    }
    let after = daemon.detail("demo.worker@arm").await.exec;
    assert_eq!(before, after, "same argument and port after relaunch");
    assert_eq!(after[3], "so_arm101_urdf", "argument kept after relaunch");
    daemon.shutdown().await;
}

#[tokio::test]
async fn clean_shutdown_leaves_no_snapshot_to_restore() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.listener@one".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@one", ActiveState::Active)
        .await;
    let snapshot = workspace.file(".lucy/run/instances.json");
    assert!(snapshot.exists(), "snapshot written while running");
    daemon.shutdown().await;
    assert!(
        !snapshot.exists(),
        "clean shutdown must clear the snapshot: nothing to relaunch"
    );

    // A fresh daemon does not relaunch anything: the template is listed, no instance.
    let _ = std::fs::remove_file(address_file(workspace.path()));
    let _ = std::fs::remove_file(ws_address_file(workspace.path()));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.drain();
    let reply = daemon.client.request(Command::List).await.unwrap();
    let lucyd_proto::Reply::Modules { modules } = reply else {
        panic!("expected modules");
    };
    let demo = modules.iter().find(|m| m.id == "demo").unwrap();
    assert!(
        demo.units
            .iter()
            .all(|u| !u.name.contains('@') || u.name.ends_with('@')),
        "no concrete instance may be listed: {:?}",
        demo.units.iter().map(|u| &u.name).collect::<Vec<_>>()
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn instances_command_reports_running_instances_with_ports() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.listener@one".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@one", ActiveState::Active)
        .await;
    let reply = daemon.client.request(Command::Instances).await.unwrap();
    let lucyd_proto::Reply::Instances { instances } = reply else {
        panic!("expected instances, got {reply:?}");
    };
    assert_eq!(instances.len(), 1);
    assert_eq!(instances[0].instance, "one");
    assert_eq!(instances[0].ports.len(), 1);
    assert_eq!(instances[0].ports[0].unit, "demo.listener@one");
    assert!((21000..=21999).contains(&instances[0].ports[0].port));
    daemon.shutdown().await;
}
