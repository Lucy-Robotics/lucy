mod support;

use std::time::{Duration, Instant};

use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, is_alive, start, Daemon, Workspace};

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
            args: vec![],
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
            args: vec![],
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

#[tokio::test]
async fn stop_ends_a_service_before_its_stop_timeout() {
    let workspace = Workspace::with_module(&format!(
        "[units.polite]\ntype = \"service\"\nexec = {}\nstop_timeout = 60\n",
        exec(&["sleep"])
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.polite")).await.unwrap();
    daemon.wait_for("demo.polite", ActiveState::Active).await;
    daemon.wait_for_log("demo.polite", "ready").await;
    daemon
        .send(Command::Stop {
            unit: "demo.polite".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.polite", ActiveState::Inactive).await;
    daemon.shutdown().await;
}

#[cfg(windows)]
#[tokio::test]
async fn a_cmd_script_on_the_path_of_the_unit_runs_by_its_bare_name() {
    let workspace = Workspace::with_module("");
    std::fs::write(workspace.file("yarn"), "#!/bin/sh\nexit 1\n").unwrap();
    std::fs::write(workspace.file("yarn.cmd"), "@echo off\r\necho ran %1\r\n").unwrap();
    let path = format!(
        "{};{}",
        workspace.path().display(),
        std::env::var("PATH").unwrap()
    )
    .replace('%', "%%");
    std::fs::write(
        workspace.path().join("demo").join("module.toml"),
        format!(
            "[units.panel]\ntype = \"oneshot\"\nexec = [\"yarn\", \"dev\"]\nenv = {{ PATH = '{path}' }}\n"
        ),
    )
    .unwrap();
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.panel")).await.unwrap();
    daemon.wait_for("demo.panel", ActiveState::Active).await;
    daemon.wait_for_log("demo.panel", "ran dev").await;
    daemon.shutdown().await;
}

#[cfg(unix)]
#[tokio::test]
async fn a_stop_after_its_terminal_closed_still_stops_the_units() {
    let workspace = Workspace::with_module(&format!(
        "[units.worker]\ntype = \"service\"\nexec = {}\n",
        exec(&["sleep"])
    ));
    let (terminal, stderr) = std::io::pipe().unwrap();
    let mut daemon =
        Daemon::attach(Daemon::spawn_with_stderr(&workspace, stderr), &workspace).await;
    daemon.send(start("demo.worker")).await.unwrap();
    daemon.wait_for("demo.worker", ActiveState::Active).await;
    let worker = daemon.detail("demo.worker").await.pid.unwrap();

    drop(terminal);
    assert!(daemon.terminate().await.success());
    assert!(!is_alive(worker));
}

#[cfg(unix)]
#[tokio::test]
async fn closing_the_terminal_stops_the_units() {
    let workspace = Workspace::with_module(&format!(
        "[units.robot]\ntype = \"service\"\nexec = {}\n",
        exec(&["sleep"])
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.robot")).await.unwrap();
    daemon.wait_for("demo.robot", ActiveState::Active).await;
    daemon.wait_for_log("demo.robot", "ready").await;
    let Reply::Unit { unit } = daemon
        .client
        .request(Command::Get {
            unit: "demo.robot".into(),
        })
        .await
        .unwrap()
    else {
        panic!("expected a unit");
    };
    unsafe { libc::kill(daemon.pid() as libc::pid_t, libc::SIGHUP) };
    wait_gone(unit.pid.unwrap()).await;
}
