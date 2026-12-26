mod support;

use std::time::{Duration, Instant};

use lucyd_proto::{ActiveState, Command};
use support::{exec, Daemon, Workspace};

const STARTING: &str = "lucyd: starting";

#[tokio::test]
async fn restarting_a_required_unit_restarts_its_running_dependents() {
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
    let base_before = daemon.detail("demo.base").await.pid.unwrap();
    let top_before = daemon.detail("demo.top").await.pid.unwrap();
    daemon
        .send(Command::Restart {
            unit: "demo.base".into(),
        })
        .await
        .unwrap();
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        let base = daemon.detail("demo.base").await;
        let top = daemon.detail("demo.top").await;
        let moved = |pid: Option<u32>, before| pid.is_some_and(|pid| pid != before);
        if moved(base.pid, base_before)
            && moved(top.pid, top_before)
            && top.summary.state == ActiveState::Active
        {
            break;
        }
        assert!(
            Instant::now() < deadline,
            "restart did not bring both units back"
        );
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    daemon.drain();
    assert!(
        daemon.first_time("demo.top", ActiveState::Deactivating)
            < daemon.first_time("demo.base", ActiveState::Deactivating)
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn stopping_a_unit_waiting_to_restart_cancels_the_pending_restart() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.flaky]
type = "service"
exec = {fail}
restart = "on-failure"
restart_sec = 0.5
"#,
        fail = exec(&["exit", "1"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.flaky".into(),
            args: vec![],
        })
        .await
        .unwrap();
    let deadline = Instant::now() + Duration::from_secs(10);
    while daemon.count_logged("demo.flaky", STARTING).await < 2 {
        assert!(Instant::now() < deadline, "the unit was never restarted");
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    daemon
        .send(Command::Stop {
            unit: "demo.flaky".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.flaky", ActiveState::Inactive).await;
    let starts = daemon.count_logged("demo.flaky", STARTING).await;
    tokio::time::sleep(Duration::from_millis(1500)).await;
    assert_eq!(daemon.count_logged("demo.flaky", STARTING).await, starts);
    assert_eq!(
        daemon.detail("demo.flaky").await.summary.state,
        ActiveState::Inactive
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn restarting_a_target_restarts_its_own_members_only() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.shared]
type = "service"
exec = {sleep}

[units."svc@"]
type = "service"
exec = {sleep}
requires = ["demo.shared"]
after = ["demo.shared"]

[units."robot@"]
type = "target"
requires = ["demo.svc@%i"]
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    for instance in ["x", "y"] {
        daemon
            .send(Command::Start {
                unit: format!("demo.robot@{instance}"),
                args: vec![],
            })
            .await
            .unwrap();
        daemon
            .wait_for(&format!("demo.svc@{instance}"), ActiveState::Active)
            .await;
    }
    let shared = daemon.detail("demo.shared").await.pid.unwrap();
    let svc_x = daemon.detail("demo.svc@x").await.pid.unwrap();
    let svc_y = daemon.detail("demo.svc@y").await.pid.unwrap();
    daemon
        .send(Command::Restart {
            unit: "demo.robot@x".into(),
        })
        .await
        .unwrap();
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        let now = daemon.detail("demo.svc@x").await;
        if now.pid.is_some_and(|pid| pid != svc_x) && now.summary.state == ActiveState::Active {
            break;
        }
        assert!(
            Instant::now() < deadline,
            "member of the restarted target was not relaunched"
        );
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    assert_eq!(daemon.detail("demo.svc@y").await.pid.unwrap(), svc_y);
    assert_eq!(daemon.detail("demo.shared").await.pid.unwrap(), shared);
    daemon.shutdown().await;
}

/// The hardware stack before and after calibration: the gate (`calibrated@`) fails, so
/// the service that requires it (`control@`) fails too, and the target stays up because
/// it only wants that service. Once the gate can pass, restarting the target replays
/// the gate and brings the failed service back. A member stopped on purpose stays down.
#[tokio::test]
async fn restarting_a_target_brings_back_members_a_failed_oneshot_took_down() {
    let flags = tempfile::tempdir().unwrap();
    let flag = flags.path().join("calibrated");
    let workspace = Workspace::with_module(&format!(
        r#"
[units.gate]
type = "oneshot"
exec = {gate}

[units.svc]
type = "service"
exec = {sleep}
requires = ["demo.gate"]
after = ["demo.gate"]

[units.kept]
type = "service"
exec = {sleep}

[units.stack]
type = "target"
wants = ["demo.svc", "demo.kept"]
"#,
        gate = exec(&["exists", flag.to_str().unwrap()]),
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.stack".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.svc", ActiveState::Failed).await;
    daemon.wait_for("demo.kept", ActiveState::Active).await;
    daemon.wait_for("demo.stack", ActiveState::Active).await;
    daemon
        .send(Command::Stop {
            unit: "demo.kept".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.kept", ActiveState::Inactive).await;
    let kept_starts = daemon.count_logged("demo.kept", STARTING).await;

    std::fs::write(&flag, "").unwrap();
    daemon
        .send(Command::Restart {
            unit: "demo.stack".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.svc", ActiveState::Active).await;
    assert_eq!(
        daemon.detail("demo.gate").await.summary.state,
        ActiveState::Active
    );
    assert_eq!(
        daemon.detail("demo.kept").await.summary.state,
        ActiveState::Inactive
    );
    assert_eq!(
        daemon.count_logged("demo.kept", STARTING).await,
        kept_starts
    );
    daemon.shutdown().await;
}
