mod support;

use std::time::Duration;

use lucyd_proto::{ActiveState, Command};
use support::{exec, start, Daemon, Workspace};
use tokio::time::{sleep, timeout};

fn units(router: &str) -> String {
    format!(
        r#"
[units."emulated@"]
type = "target"
env = {{ USB_PORT = "fake/%i" }}
requires = ["demo.robot@%i"]

[units."robot@"]
type = "target"
requires = ["demo.bridge@%i", "demo.router@%i"]

[units."bridge@"]
type = "service"
exec = {bridge}

[units."router@"]
type = "service"
exec = {router}
stop_timeout = 1

[units."tool@"]
type = "service"
exec = {sleep}
requires = ["demo.router@%i"]
"#,
        bridge = exec(&["print-env", "USB_PORT"]),
        router = exec(&[router]),
        sleep = exec(&["sleep"]),
    )
}

async fn start_and_read(daemon: &mut Daemon, target: &str, port: &str) {
    daemon.send(start(target)).await.unwrap();
    daemon.wait_for(target, ActiveState::Active).await;
    let printed = format!("USB_PORT={port}");
    timeout(Duration::from_secs(10), async {
        while last_printed(daemon).await.as_ref() != Some(&printed) {
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .unwrap_or_else(|_| panic!("{target}: the bridge never printed `{printed}`"));
}

async fn last_printed(daemon: &Daemon) -> Option<String> {
    let logs = daemon.detail("demo.bridge@arm").await.logs;
    logs.into_iter().rfind(|line| line.starts_with("USB_PORT="))
}

async fn stop(daemon: &mut Daemon, target: &str) {
    daemon
        .send(Command::Stop {
            unit: target.into(),
        })
        .await
        .unwrap();
    daemon.wait_for(target, ActiveState::Inactive).await;
    daemon
        .wait_for("demo.bridge@arm", ActiveState::Inactive)
        .await;
}

#[tokio::test]
async fn the_env_of_a_target_reaches_what_it_requires_only_while_it_runs() {
    let workspace = Workspace::with_module(&units("sleep"));
    let mut daemon = Daemon::start(&workspace).await;
    for (target, port) in [
        ("demo.robot@arm", ""),
        ("demo.emulated@arm", "fake/arm"),
        ("demo.robot@arm", ""),
    ] {
        start_and_read(&mut daemon, target, port).await;
        stop(&mut daemon, target).await;
    }
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_running_instance_keeps_its_env() {
    let workspace = Workspace::with_module(&units("sleep"));
    let mut daemon = Daemon::start(&workspace).await;
    start_and_read(&mut daemon, "demo.robot@arm", "").await;
    let error = daemon.send(start("demo.emulated@arm")).await.unwrap_err();
    assert!(
        error.contains("instance `arm` runs with another `env` than `demo.emulated@arm`"),
        "{error}"
    );
    stop(&mut daemon, "demo.robot@arm").await;

    start_and_read(&mut daemon, "demo.emulated@arm", "fake/arm").await;
    start_and_read(&mut daemon, "demo.robot@arm", "fake/arm").await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_tool_left_running_does_not_keep_the_env_of_a_stopped_target() {
    let workspace = Workspace::with_module(&units("sleep"));
    let mut daemon = Daemon::start(&workspace).await;
    start_and_read(&mut daemon, "demo.emulated@arm", "fake/arm").await;
    let snapshot = std::fs::read_to_string(workspace.file(".lucy/run/instances.json")).unwrap();
    assert!(snapshot.contains(r#""relaunch": false"#), "{snapshot}");
    daemon.send(start("demo.tool@arm")).await.unwrap();
    daemon.wait_for("demo.tool@arm", ActiveState::Active).await;
    stop(&mut daemon, "demo.emulated@arm").await;

    start_and_read(&mut daemon, "demo.robot@arm", "").await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_start_right_after_a_stop_never_keeps_a_unit_with_the_old_env() {
    let workspace = Workspace::with_module(&units("ignore-term"));
    let mut daemon = Daemon::start(&workspace).await;
    start_and_read(&mut daemon, "demo.robot@arm", "").await;
    daemon.wait_for_log("demo.router@arm", "ready").await;
    let unit = "demo.robot@arm".into();
    daemon.send(Command::Stop { unit }).await.unwrap();
    let error = daemon.send(start("demo.emulated@arm")).await.unwrap_err();
    assert!(error.contains("another `env`"), "{error}");
    daemon
        .wait_for("demo.router@arm", ActiveState::Inactive)
        .await;

    start_and_read(&mut daemon, "demo.emulated@arm", "fake/arm").await;
    daemon.shutdown().await;
}
