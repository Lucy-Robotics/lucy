mod support;

use std::time::Duration;

use lucyd_proto::{ActiveState, Command};
use support::{exec, Daemon, Workspace};

#[tokio::test]
async fn a_timer_starts_its_unit_once_after_on_active_sec() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.job]
type = "service"
exec = {sleep}

[units.later]
type = "timer"
unit = "demo.job"
on_active_sec = 0.3
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.later".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.later", ActiveState::Active).await;
    assert_eq!(daemon.states.get("demo.job"), None);
    let timer = daemon.detail("demo.later").await.timer.unwrap();
    assert_eq!(timer.unit, "demo.job");
    assert!(timer.next_unix_ms.is_some());
    daemon.wait_for("demo.job", ActiveState::Active).await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_repeating_timer_reruns_a_oneshot() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.job]
type = "oneshot"
exec = {quick}

[units.every]
type = "timer"
unit = "demo.job"
on_active_sec = 0.1
on_unit_active_sec = 0.3
"#,
        quick = exec(&["exit", "0"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.every".into(),
            args: vec![],
        })
        .await
        .unwrap();
    for _ in 0..3 {
        daemon.wait_for("demo.job", ActiveState::Active).await;
        daemon.wait_for("demo.job", ActiveState::Inactive).await;
    }
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_stopped_timer_no_longer_starts_its_unit() {
    let workspace = Workspace::with_module(&format!(
        r#"
[units.job]
type = "service"
exec = {sleep}

[units.later]
type = "timer"
unit = "demo.job"
on_active_sec = 0.5
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.later".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.later", ActiveState::Active).await;
    daemon
        .send(Command::Stop {
            unit: "demo.later".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.later", ActiveState::Inactive).await;
    tokio::time::sleep(Duration::from_millis(900)).await;
    daemon.drain();
    assert_eq!(daemon.states.get("demo.job"), None);
    daemon.shutdown().await;
}

fn problems(units: &str) -> Vec<String> {
    let workspace = Workspace::with_module(units);
    lucyd::registry::Registry::load(workspace.path())
        .unwrap()
        .check()
}

#[test]
fn check_rejects_badly_declared_timers() {
    let base = "[units.job]\ntype = \"service\"\nexec = [\"x\"]\n[units.t]\ntype = \"timer\"\n";
    for (extra, expected) in [
        ("", "needs `unit`"),
        ("unit = \"demo.job\"\n", "needs `on_active_sec`"),
        ("unit = \"demo.nope\"\non_active_sec = 1\n", "no unit"),
        (
            "unit = \"demo.t\"\non_active_sec = 1\n",
            "cannot start itself",
        ),
        (
            "unit = \"demo.job\"\non_unit_active_sec = 0\n",
            "expected a number",
        ),
        (
            "unit = \"demo.job\"\nexec = [\"x\"]\non_active_sec = 1\n",
            "runs no `exec`",
        ),
    ] {
        let found = problems(&format!("{base}{extra}"));
        assert!(
            found.iter().any(|problem| problem.contains(expected)),
            "{extra:?} gave {found:?}, expected `{expected}`"
        );
    }
    assert_eq!(
        problems(&format!("{base}unit = \"demo.job\"\non_active_sec = 1\n")),
        Vec::<String>::new()
    );
    assert!(
        problems("[units.job]\ntype = \"service\"\nexec = [\"x\"]\non_active_sec = 1\n")
            .iter()
            .any(|problem| problem.contains("only for a timer"))
    );
}
