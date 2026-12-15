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
            arg: None,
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
            arg: None,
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
