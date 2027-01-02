mod support;

use std::path::Path;

use lucyd_proto::address::{address_file, ws_address_file};
use lucyd_proto::{ActiveState, Command};
use support::{exec, start, Daemon, Workspace};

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
            args: vec![],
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
            args: vec![],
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
            args: vec![],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@three", ActiveState::Active)
        .await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_unit_started_again_leaves_a_port_another_program_took_meanwhile() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    for unit in ["demo.serial@one", "demo.listener@one"] {
        daemon.send(start(unit)).await.unwrap();
        daemon.wait_for(unit, ActiveState::Active).await;
    }
    let port = port_of(&daemon, "demo.listener@one").await;
    daemon.send(start("demo.listener@one")).await.unwrap();
    assert_eq!(
        port_of(&daemon, "demo.listener@one").await,
        port,
        "a running unit keeps its port"
    );

    daemon
        .send(Command::Stop {
            unit: "demo.listener@one".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@one", ActiveState::Inactive)
        .await;
    let _other_program = std::net::TcpListener::bind(("127.0.0.1", port)).unwrap();
    daemon.send(start("demo.listener@one")).await.unwrap();
    assert_ne!(port_of(&daemon, "demo.listener@one").await, port);
    daemon
        .wait_for("demo.listener@one", ActiveState::Active)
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
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.serial@a", ActiveState::Active).await;

    // demo.serial@ declares the fixed exclusive resource /dev/ttyUSB0.
    let error = daemon
        .send(Command::Start {
            unit: "demo.serial@b".into(),
            args: vec![],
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
            args: vec![],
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
        worker = exec(&["listen", "%p", "%1"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.worker@arm".into(),
            args: vec!["so_arm101_urdf".into()],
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
    let daemon = Daemon::start(&workspace).await;
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(15);
    loop {
        // Read the state, not the events: the instance is restored before this client
        // subscribes, so its `Active` event may already have been broadcast.
        let detail = daemon.detail("demo.worker@arm").await;
        if detail.summary.state == ActiveState::Active {
            break;
        }
        if std::time::Instant::now() > deadline {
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
            args: vec![],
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
            args: vec![],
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

#[tokio::test]
async fn units_beside_a_zenoh_router_talk_to_it_unless_they_say_otherwise() {
    let _guard = PORT_LOCK.lock().await;
    let node = exec(&[
        "print-env",
        "RMW_IMPLEMENTATION",
        "ZENOH_SESSION_CONFIG_URI",
    ]);
    let workspace = Workspace::with_module(&format!(
        r#"
[units."zenohd@"]
type = "service"
exec = {router}

[units."zenohd@".resources]
tcp_ports = 1

[units."node@"]
type = "service"
exec = {node}
requires = ["demo.zenohd@%i"]

[units."other_rmw@"]
type = "service"
exec = {node}
env = {{ RMW_IMPLEMENTATION = "mine" }}
requires = ["demo.zenohd@%i"]
"#,
        router = exec(&["sleep"]),
    ));
    let daemon = Daemon::start(&workspace).await;
    for unit in ["demo.node@arm", "demo.other_rmw@arm"] {
        daemon.send(support::start(unit)).await.unwrap();
    }

    daemon
        .wait_for_log("demo.node@arm", "RMW_IMPLEMENTATION=rmw_zenoh_cpp")
        .await;
    let config = Path::new("arm").join("zenoh_client.json");
    daemon
        .wait_for_log("demo.node@arm", &config.display().to_string())
        .await;
    daemon
        .wait_for_log("demo.other_rmw@arm", "RMW_IMPLEMENTATION=mine")
        .await;
    let session =
        std::fs::read_to_string(workspace.file(".lucy/run/arm/zenoh_client.json")).unwrap();
    let session: serde_json::Value = serde_json::from_str(&session).unwrap();
    assert_eq!(
        session["listen"]["endpoints"],
        serde_json::json!(["tcp/127.0.0.1:0"]),
        "the nodes of a robot only listen on loopback"
    );
    assert_eq!(
        session["transport"]["shared_memory"]["enabled"], false,
        "a busy computer loses the latched messages kept in shared memory"
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_exec_ready_check_runs_with_the_environment_of_its_unit() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."zenohd@"]
type = "service"
exec = {sleep}

[units."zenohd@".resources]
tcp_ports = 1

[units."node@"]
type = "service"
exec = {sleep}
ready = {{ exec = {rmw_is_zenoh}, timeout = 5 }}
requires = ["demo.zenohd@%i"]

[units."named@"]
type = "service"
exec = {sleep}
ready = {{ exec = {instance_is_arm}, timeout = 5 }}
"#,
        sleep = exec(&["sleep"]),
        rmw_is_zenoh = exec(&["env-is", "RMW_IMPLEMENTATION", "rmw_zenoh_cpp"]),
        instance_is_arm = exec(&["env-is", "LUCY_INSTANCE", "arm"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    for unit in ["demo.node@arm", "demo.named@arm"] {
        daemon.send(support::start(unit)).await.unwrap();
        daemon.wait_for(unit, ActiveState::Active).await;
    }
    daemon.shutdown().await;
}

#[tokio::test]
async fn two_units_of_one_instance_get_distinct_ports() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."a@"]
type = "service"
exec = {a}
ready = {{ tcp = "%p", timeout = 5 }}

[units."a@".resources]
tcp_ports = 1

[units."b@"]
type = "service"
exec = {b}
ready = {{ tcp = "%p", timeout = 5 }}

[units."b@".resources]
tcp_ports = 1

[units."both@"]
type = "target"
requires = ["demo.a@%i", "demo.b@%i"]
"#,
        a = exec(&["listen", "%p"]),
        b = exec(&["listen", "%p"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.both@x".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.a@x", ActiveState::Active).await;
    daemon.wait_for("demo.b@x", ActiveState::Active).await;
    let a = daemon.detail("demo.a@x").await.exec[2].clone();
    let b = daemon.detail("demo.b@x").await.exec[2].clone();
    assert_ne!(a, b, "units of one instance must not share a port");
    daemon.shutdown().await;
}

#[tokio::test]
async fn template_asking_for_several_ports_is_refused() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."greedy@"]
type = "service"
exec = {sleep}

[units."greedy@".resources]
tcp_ports = 2
"#,
        sleep = exec(&["sleep"]),
    ));
    let daemon = Daemon::start(&workspace).await;
    let result = daemon
        .send(Command::Start {
            unit: "demo.greedy@x".into(),
            args: vec![],
        })
        .await;
    assert!(result.is_err(), "tcp_ports = 2 must be refused: {result:?}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_snapshot_from_another_boot_relaunches_nothing() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = port_workspace();
    let runtime = lucyd_proto::address::runtime_dir(workspace.path());
    std::fs::create_dir_all(&runtime).unwrap();
    let snapshot = serde_json::json!([{
        "instance": "arm", "boot_id": "other-boot", "units": [{ "name": "demo.serial@arm" }]
    }]);
    let file = runtime.join("instances.json");
    std::fs::write(&file, snapshot.to_string()).unwrap();
    let daemon = Daemon::start(&workspace).await;
    let left = std::fs::read_to_string(&file).unwrap_or_default();
    assert!(!left.contains("arm"), "still recorded: {left}");
    daemon.shutdown().await;
}

#[cfg(target_os = "linux")]
mod stale_snapshot {
    use super::*;
    use std::os::unix::process::CommandExt;

    fn foreign_group_leader() -> std::process::Child {
        std::process::Command::new("sleep")
            .arg("60")
            .process_group(0)
            .spawn()
            .unwrap()
    }

    fn start_time(pid: u32) -> String {
        let stat = std::fs::read_to_string(format!("/proc/{pid}/stat")).unwrap();
        stat.rsplit_once(')')
            .unwrap()
            .1
            .split_whitespace()
            .nth(19)
            .unwrap()
            .to_string()
    }

    fn write_snapshot(
        workspace: &Workspace,
        pid: u32,
        started: &str,
        boot_id: &str,
        relaunch: bool,
    ) {
        let runtime = lucyd_proto::address::runtime_dir(workspace.path());
        std::fs::create_dir_all(&runtime).unwrap();
        let snapshot = serde_json::json!([{
            "instance": "arm", "arg": "x", "boot_id": boot_id, "relaunch": relaunch,
            "units": [{ "name": "demo.serial@arm", "pid": pid, "started": started }]
        }]);
        std::fs::write(runtime.join("instances.json"), snapshot.to_string()).unwrap();
    }

    fn current_boot_id() -> String {
        std::fs::read_to_string("/proc/sys/kernel/random/boot_id")
            .unwrap()
            .trim()
            .to_string()
    }

    #[tokio::test]
    async fn snapshot_from_another_boot_kills_nothing() {
        let _guard = PORT_LOCK.lock().await;
        let workspace = port_workspace();
        let mut child = foreign_group_leader();
        let pid = child.id();
        write_snapshot(&workspace, pid, &start_time(pid), "other-boot", true);
        let daemon = Daemon::start(&workspace).await;
        assert!(
            support::is_alive(pid),
            "a pid from another boot must survive"
        );
        daemon.shutdown().await;
        child.kill().unwrap();
        let _ = child.wait();
    }

    #[tokio::test]
    async fn reused_pid_is_not_killed() {
        let _guard = PORT_LOCK.lock().await;
        let workspace = port_workspace();
        let mut child = foreign_group_leader();
        let pid = child.id();
        write_snapshot(&workspace, pid, "1", &current_boot_id(), true);
        let daemon = Daemon::start(&workspace).await;
        assert!(
            support::is_alive(pid),
            "a pid with another start time must survive"
        );
        daemon.shutdown().await;
        child.kill().unwrap();
        let _ = child.wait();
    }

    #[tokio::test]
    async fn a_restored_instance_starts_before_any_client_connects() {
        let _guard = PORT_LOCK.lock().await;
        let workspace = port_workspace();
        let mut child = foreign_group_leader();
        let leftover = child.id();
        write_snapshot(
            &workspace,
            leftover,
            &start_time(leftover),
            &current_boot_id(),
            true,
        );
        let process = Daemon::spawn(&workspace);
        workspace
            .wait_for_snapshot("instance not relaunched without a client", |snapshot| {
                snapshot
                    .as_array()?
                    .iter()
                    .any(|entry| {
                        entry["units"].as_array().into_iter().flatten().any(|unit| {
                            unit["name"] == "demo.serial@arm"
                                && unit["pid"]
                                    .as_u64()
                                    .is_some_and(|pid| pid != u64::from(leftover))
                        })
                    })
                    .then_some(())
            })
            .await;
        let _ = child.wait();
        Daemon::attach(process, &workspace).await.shutdown().await;
    }

    #[tokio::test]
    async fn our_leftover_is_reaped_and_a_no_relaunch_instance_stays_stopped() {
        let _guard = PORT_LOCK.lock().await;
        let workspace = port_workspace();
        let mut child = foreign_group_leader();
        let pid = child.id();
        write_snapshot(&workspace, pid, &start_time(pid), &current_boot_id(), false);
        let daemon = Daemon::start(&workspace).await;
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(5);
        while child.try_wait().unwrap().is_none() {
            assert!(std::time::Instant::now() < deadline, "leftover not reaped");
            tokio::time::sleep(std::time::Duration::from_millis(20)).await;
        }
        let state = daemon.detail("demo.serial@arm").await.summary.state;
        assert_eq!(
            state,
            ActiveState::Inactive,
            "relaunch = false stays stopped"
        );
        daemon.shutdown().await;
    }
}

#[tokio::test]
async fn a_refused_start_leaves_no_argument_recorded() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."held@"]
type = "service"
exec = {sleep}

[units."held@".resources]
exclusive = ["/dev/ttyUSB0"]

[units."clash@"]
type = "service"
exec = {sleep}

[units."clash@".resources]
exclusive = ["/dev/ttyUSB0"]

[units."show@"]
type = "service"
exec = {show}

[units."ported@"]
type = "service"
exec = {ported}

[units."ported@".resources]
tcp_ports = 1
exclusive = ["/dev/ttyUSB0"]
"#,
        sleep = exec(&["sleep"]),
        show = exec(&["sleep", "%1"]),
        ported = exec(&["sleep", "%1", "%p"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.held@a".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.held@a", ActiveState::Active).await;
    let before = daemon.detail("demo.show@b").await.exec;
    assert_eq!(before[2], "b", "%1 defaults to the instance: {before:?}");

    // Refused on the exclusive resource, after the argument was already expanded.
    let error = daemon
        .send(Command::Start {
            unit: "demo.clash@b".into(),
            args: vec!["stale".into()],
        })
        .await
        .unwrap_err();
    assert!(error.contains("already held by instance `a`"), "{error}");

    // Nothing of the refused start stays recorded.
    let after = daemon.detail("demo.show@b").await.exec;
    assert_eq!(after, before, "the refused argument must not leak");

    // A refused port-holding unit leaves the instances report unchanged too.
    let report = |reply| {
        let lucyd_proto::Reply::Instances { instances } = reply else {
            panic!("expected instances, got {reply:?}");
        };
        instances
            .iter()
            .map(|entry| (entry.instance.clone(), entry.ports.len()))
            .collect::<Vec<_>>()
    };
    let instances = report(daemon.client.request(Command::Instances).await.unwrap());
    let error = daemon
        .send(Command::Start {
            unit: "demo.ported@b".into(),
            args: vec!["stale".into()],
        })
        .await
        .unwrap_err();
    assert!(error.contains("already held by instance `a`"), "{error}");
    let again = report(daemon.client.request(Command::Instances).await.unwrap());
    assert_eq!(again, instances, "no instance or port may appear");
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_later_unit_keeps_the_exclusive_resources_of_its_instance() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.serial@a".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.serial@a", ActiveState::Active).await;

    daemon
        .send(Command::Start {
            unit: "demo.listener@a".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.listener@a", ActiveState::Active)
        .await;

    let error = daemon
        .send(Command::Start {
            unit: "demo.serial@b".into(),
            args: vec![],
        })
        .await
        .unwrap_err();
    assert!(error.contains("already held by instance `a`"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_stopped_unit_of_an_earlier_use_does_not_decide_relaunch() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."robot@"]
type = "service"
exec = {sleep}
relaunch = false

[units."sim@"]
type = "service"
exec = {sleep}
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.robot@arm".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.robot@arm", ActiveState::Active).await;
    daemon
        .send(Command::Stop {
            unit: "demo.robot@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.robot@arm", ActiveState::Inactive)
        .await;

    daemon
        .send(Command::Start {
            unit: "demo.sim@arm".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.sim@arm", ActiveState::Active).await;

    let (snapshot, arm) = workspace
        .wait_for_snapshot("arm never in the snapshot", |snapshot| {
            snapshot_entry(snapshot, "arm")
        })
        .await;
    assert_eq!(arm["relaunch"], true, "snapshot: {snapshot}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_target_still_starting_keeps_its_relaunch_prohibition() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."robot@"]
type = "target"
requires = ["demo.bridge@%i", "demo.slow@%i"]
relaunch = false

[units."bridge@"]
type = "service"
exec = {sleep}

[units."slow@"]
type = "service"
exec = {sleep}
ready = {{ tcp = "%p", timeout = 60 }}

[units."slow@".resources]
tcp_ports = 1
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.robot@arm".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.bridge@arm", ActiveState::Active)
        .await;

    let (snapshot, arm) = workspace
        .wait_for_snapshot("arm never in the snapshot", |snapshot| {
            snapshot_entry(snapshot, "arm")
        })
        .await;
    assert_eq!(arm["relaunch"], false, "snapshot: {snapshot}");
    assert!(
        arm["units"]
            .as_array()
            .unwrap()
            .iter()
            .any(|unit| unit["name"] == "demo.robot@arm"),
        "snapshot: {snapshot}"
    );
    daemon.shutdown().await;
}

fn snapshot_entry(snapshot: &serde_json::Value, instance: &str) -> Option<serde_json::Value> {
    snapshot
        .as_array()?
        .iter()
        .find(|entry| entry["instance"] == instance)
        .cloned()
}

async fn wait_for_survivor(
    workspace: &Workspace,
    survivor: &str,
    stopped: &[&str],
) -> (serde_json::Value, serde_json::Value) {
    workspace
        .wait_for_snapshot("the stopped units never left the snapshot", |snapshot| {
            let arm = snapshot_entry(snapshot, "arm")?;
            let units = arm["units"].as_array()?;
            let recorded = |name: &str| units.iter().any(|unit| unit["name"] == name);
            (recorded(survivor) && !stopped.iter().any(|name| recorded(name))).then_some(arm)
        })
        .await
}

#[cfg(unix)]
async fn assert_a_crash_kills_the_survivor_and_relaunches_nothing(
    workspace: &Workspace,
    daemon: Daemon,
    arm: &serde_json::Value,
    survivor: &str,
    units: &[&str],
) {
    let pid = arm["units"]
        .as_array()
        .unwrap()
        .iter()
        .find(|unit| unit["name"] == survivor)
        .and_then(|unit| unit["pid"].as_u64())
        .expect("the survivor has a pid") as u32;
    unsafe {
        libc::kill(daemon.pid() as i32, libc::SIGKILL);
    }
    drop(daemon);
    let outlived_lucyd = support::is_alive(pid);
    let _ = std::fs::remove_file(address_file(workspace.path()));
    let _ = std::fs::remove_file(ws_address_file(workspace.path()));
    let daemon = Daemon::start(workspace).await;
    assert!(outlived_lucyd, "{survivor} must outlive the crash");

    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(5);
    while support::is_alive(pid) {
        assert!(
            std::time::Instant::now() < deadline,
            "{survivor} not reaped"
        );
        tokio::time::sleep(std::time::Duration::from_millis(20)).await;
    }
    let reply = daemon.client.request(Command::Instances).await.unwrap();
    let lucyd_proto::Reply::Instances { instances } = reply else {
        panic!("expected instances, got {reply:?}");
    };
    assert!(instances.is_empty(), "relaunched: {instances:?}");
    for unit in units {
        let state = daemon.detail(unit).await.summary.state;
        assert_eq!(state, ActiveState::Inactive, "{unit} was relaunched");
    }
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_stopping_instance_keeps_the_relaunch_prohibition_of_its_stopped_target() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."root@"]
type = "target"
requires = ["demo.child@%i"]
relaunch = false

[units."child@"]
type = "service"
exec = {child}
"#,
        child = exec(&["ignore-term"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(support::start("demo.root@arm")).await.unwrap();
    daemon.wait_for("demo.root@arm", ActiveState::Active).await;
    daemon.wait_for_log("demo.child@arm", "ready").await;
    daemon
        .send(Command::Stop {
            unit: "demo.root@arm".into(),
        })
        .await
        .unwrap();

    let (snapshot, arm) = wait_for_survivor(&workspace, "demo.child@arm", &["demo.root@arm"]).await;
    assert_eq!(arm["relaunch"], false, "snapshot: {snapshot}");

    #[cfg(unix)]
    assert_a_crash_kills_the_survivor_and_relaunches_nothing(
        &workspace,
        daemon,
        &arm,
        "demo.child@arm",
        &["demo.root@arm", "demo.child@arm"],
    )
    .await;
    #[cfg(not(unix))]
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_unit_outliving_its_target_keeps_the_relaunch_prohibition() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = Workspace::with_module(&format!(
        r#"
[units."stack@"]
type = "target"
requires = ["demo.rsp@%i"]
wants = ["demo.control@%i"]
relaunch = false

[units."rsp@"]
type = "service"
exec = {sleep}

[units."control@"]
type = "service"
exec = {sleep}
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(support::start("demo.stack@arm")).await.unwrap();
    daemon.wait_for("demo.stack@arm", ActiveState::Active).await;
    daemon
        .wait_for("demo.control@arm", ActiveState::Active)
        .await;
    daemon
        .send(Command::Stop {
            unit: "demo.rsp@arm".into(),
        })
        .await
        .unwrap();

    let (snapshot, arm) = wait_for_survivor(
        &workspace,
        "demo.control@arm",
        &["demo.stack@arm", "demo.rsp@arm"],
    )
    .await;
    assert_eq!(arm["relaunch"], false, "snapshot: {snapshot}");

    #[cfg(unix)]
    assert_a_crash_kills_the_survivor_and_relaunches_nothing(
        &workspace,
        daemon,
        &arm,
        "demo.control@arm",
        &["demo.stack@arm", "demo.rsp@arm", "demo.control@arm"],
    )
    .await;
    #[cfg(not(unix))]
    daemon.shutdown().await;
}

fn silent_port_workspace() -> Workspace {
    Workspace::with_module(&format!(
        r#"
[units."a@"]
type = "service"
exec = {sleep}
requires = ["demo.b@%i"]

[units."a@".resources]
tcp_ports = 1

[units."b@"]
type = "service"
exec = {sleep}

[units."b@".resources]
tcp_ports = 1

[units."c@"]
type = "service"
exec = {sleep}

[units."c@".resources]
tcp_ports = 1
"#,
        sleep = exec(&["sleep", "%p"]),
    ))
}

async fn port_of(daemon: &Daemon, unit: &str) -> u16 {
    let reply = daemon.client.request(Command::Instances).await.unwrap();
    let lucyd_proto::Reply::Instances { instances } = reply else {
        panic!("expected instances, got {reply:?}");
    };
    instances
        .iter()
        .flat_map(|entry| &entry.ports)
        .find(|entry| entry.unit == unit)
        .unwrap_or_else(|| panic!("no port for {unit}: {instances:?}"))
        .port
}

#[tokio::test]
async fn a_unit_started_later_leaves_a_silent_unit_its_port() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = silent_port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(support::start("demo.b@x")).await.unwrap();
    daemon.wait_for("demo.b@x", ActiveState::Active).await;
    let before = port_of(&daemon, "demo.b@x").await;

    daemon.send(support::start("demo.a@x")).await.unwrap();
    daemon.wait_for("demo.a@x", ActiveState::Active).await;
    let a = port_of(&daemon, "demo.a@x").await;
    let b = port_of(&daemon, "demo.b@x").await;
    assert_ne!(a, b, "units of one instance must not share a port");
    assert_eq!(b, before, "a running unit must keep its port");
    let exec = daemon.detail("demo.a@x").await.exec;
    assert_eq!(exec[2], a.to_string(), "%p is the reported port");
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_unrelated_unit_of_the_instance_avoids_the_port_of_a_silent_unit() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = silent_port_workspace();
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(support::start("demo.b@x")).await.unwrap();
    daemon.wait_for("demo.b@x", ActiveState::Active).await;
    let before = port_of(&daemon, "demo.b@x").await;

    daemon.send(support::start("demo.c@x")).await.unwrap();
    let c = port_of(&daemon, "demo.c@x").await;
    let b = port_of(&daemon, "demo.b@x").await;
    assert_eq!(b, before, "a running unit must keep its port");
    assert_ne!(c, b, "units of one instance must not share a port");
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_port_recorded_twice_in_a_snapshot_is_given_to_one_unit_only() {
    let _guard = PORT_LOCK.lock().await;
    let workspace = silent_port_workspace();
    let runtime = lucyd_proto::address::runtime_dir(workspace.path());
    std::fs::create_dir_all(&runtime).unwrap();
    let snapshot = serde_json::json!([{
        "instance": "x",
        "port_of": { "demo.a@x": 21500, "demo.b@x": 21500 },
        "units": [{ "name": "demo.a@x" }]
    }]);
    std::fs::write(runtime.join("instances.json"), snapshot.to_string()).unwrap();
    let daemon = Daemon::start(&workspace).await;
    let a = port_of(&daemon, "demo.a@x").await;
    let b = port_of(&daemon, "demo.b@x").await;
    assert_eq!(a, 21500, "one unit keeps the recorded port");
    assert_ne!(a, b, "units of one instance must not share a port");
    daemon.shutdown().await;
}

#[tokio::test]
async fn two_lucyd_of_one_machine_never_give_the_same_port() {
    let _guard = PORT_LOCK.lock().await;
    let (here, there) = (silent_port_workspace(), silent_port_workspace());
    let (first, second) = (Daemon::start(&here).await, Daemon::start(&there).await);
    first.send(support::start("demo.b@x")).await.unwrap();
    second.send(support::start("demo.b@x")).await.unwrap();
    assert_ne!(
        port_of(&first, "demo.b@x").await,
        port_of(&second, "demo.b@x").await,
        "a port is taken before its unit listens on it"
    );
    first.shutdown().await;
    second.shutdown().await;
}

#[tokio::test]
async fn a_recorded_port_that_another_lucyd_took_is_replaced() {
    let _guard = PORT_LOCK.lock().await;
    let (here, there) = (silent_port_workspace(), silent_port_workspace());
    let first = Daemon::start(&here).await;
    first.send(support::start("demo.b@x")).await.unwrap();
    let taken = port_of(&first, "demo.b@x").await;

    let runtime = lucyd_proto::address::runtime_dir(there.path());
    std::fs::create_dir_all(&runtime).unwrap();
    let snapshot = serde_json::json!([{
        "instance": "x",
        "port_of": { "demo.b@x": taken },
        "units": [{ "name": "demo.b@x" }]
    }]);
    std::fs::write(runtime.join("instances.json"), snapshot.to_string()).unwrap();
    let second = Daemon::start(&there).await;
    assert_ne!(port_of(&second, "demo.b@x").await, taken);
    first.shutdown().await;
    second.shutdown().await;
}
