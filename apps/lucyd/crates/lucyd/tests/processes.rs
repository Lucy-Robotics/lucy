#![cfg(unix)]

mod support;

use std::time::{Duration, Instant};

use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, is_alive, Daemon, Workspace};

async fn wait_gone(pid: u32) {
    let deadline = Instant::now() + Duration::from_secs(5);
    while is_alive(pid) {
        assert!(Instant::now() < deadline, "process {pid} survived");
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
}

#[tokio::test]
async fn shutdown_kills_the_grandchildren_of_a_service() {
    let workspace = Workspace::with_module("");
    let pid_file = workspace.file("child.pid");
    std::fs::write(
        workspace.path().join("demo").join("module.toml"),
        format!(
            "[units.parent]\ntype = \"service\"\nexec = {}\n",
            exec(&["spawn-child", pid_file.to_str().unwrap()])
        ),
    )
    .unwrap();
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.parent".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon.wait_for("demo.parent", ActiveState::Active).await;
    let deadline = Instant::now() + Duration::from_secs(5);
    while !pid_file.exists() {
        assert!(
            Instant::now() < deadline,
            "the service never spawned its child"
        );
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let child: u32 = std::fs::read_to_string(&pid_file)
        .unwrap()
        .trim()
        .parse()
        .unwrap();
    let Reply::Unit { unit } = daemon
        .client
        .request(Command::Get {
            unit: "demo.parent".into(),
        })
        .await
        .unwrap()
    else {
        panic!("expected a unit");
    };
    let parent = unit.pid.unwrap();
    daemon.shutdown().await;
    wait_gone(parent).await;
    wait_gone(child).await;
}

#[tokio::test]
async fn stop_kills_a_service_that_ignores_the_terminate_signal() {
    let workspace = Workspace::with_module(&format!(
        "[units.stubborn]\ntype = \"service\"\nexec = {}\nstop_timeout = 1\n",
        exec(&["ignore-term"])
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.stubborn".into(),
            arg: None,
        })
        .await
        .unwrap();
    daemon.wait_for("demo.stubborn", ActiveState::Active).await;
    daemon.wait_for_log("demo.stubborn", "ready").await;
    let started = Instant::now();
    daemon
        .send(Command::Stop {
            unit: "demo.stubborn".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.stubborn", ActiveState::Inactive)
        .await;
    assert!(started.elapsed() >= Duration::from_secs(1));
    daemon.shutdown().await;
}
