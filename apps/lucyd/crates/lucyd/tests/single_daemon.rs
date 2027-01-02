mod support;

use std::fs::{self, File};
use std::path::Path;
use std::time::{Duration, Instant};

use lucyd_proto::address::{address_file, runtime_dir, ws_address_file};
use support::{exec, Daemon, Workspace, PATIENCE};
#[cfg(unix)]
use {lucyd_proto::ActiveState, support::is_alive, support::start};

fn workspace_with_a_worker() -> Workspace {
    Workspace::with_module(&format!(
        r#"
[units."worker@"]
type = "service"
exec = {}
"#,
        exec(&["sleep"]),
    ))
}

fn hold_the_lock(workspace: &Path) -> File {
    fs::create_dir_all(runtime_dir(workspace)).unwrap();
    let lock = File::create(runtime_dir(workspace).join("lucyd.lock")).unwrap();
    lock.try_lock().unwrap();
    lock
}

#[tokio::test]
async fn of_two_daemons_started_together_only_the_published_one_survives() {
    let workspace = workspace_with_a_worker();
    let mut daemons = vec![Daemon::spawn(&workspace), Daemon::spawn(&workspace)];
    let deadline = Instant::now() + PATIENCE;
    let (loser, status) = loop {
        let exited = daemons
            .iter_mut()
            .enumerate()
            .find_map(|(index, daemon)| Some((index, daemon.exit_status()?)));
        if let Some(exited) = exited {
            break exited;
        }
        assert!(Instant::now() < deadline, "both daemons kept running");
        tokio::time::sleep(Duration::from_millis(20)).await;
    };
    assert!(!status.success());
    daemons.remove(loser);
    let survivor = Daemon::attach(daemons.remove(0), &workspace).await;
    survivor.shutdown().await;
}

#[tokio::test]
async fn a_daemon_refuses_a_locked_workspace_and_leaves_its_files_alone() {
    let workspace = workspace_with_a_worker();
    let _lock = hold_the_lock(workspace.path());
    let stuck = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let address = stuck.local_addr().unwrap().to_string();
    let files = [
        (address_file(workspace.path()), address.clone()),
        (ws_address_file(workspace.path()), address),
        (
            workspace.file(".lucy/run/instances.json"),
            r#"[{"instance":"one","relaunch":false,"units":[{"name":"demo.worker@one"}]}]"#.into(),
        ),
    ];
    for (path, content) in &files {
        fs::write(path, content).unwrap();
    }

    let stderr = workspace.file("stderr.txt");
    let mut daemon = Daemon::spawn_with_stderr(&workspace, File::create(&stderr).unwrap());
    let status = daemon
        .wait_exit("lucyd started on a locked workspace")
        .await;

    assert!(!status.success());
    let message = fs::read_to_string(&stderr).unwrap();
    assert!(
        message.contains("another lucyd already holds"),
        "unclear refusal: {message}"
    );
    for (path, content) in &files {
        assert_eq!(
            fs::read(path).unwrap(),
            content.as_bytes(),
            "{} changed",
            path.display()
        );
    }
}

#[cfg(unix)]
struct Leftover(u32);

#[cfg(unix)]
impl Drop for Leftover {
    fn drop(&mut self) {
        if is_alive(self.0) {
            lucyd::process::kill_group(self.0);
        }
    }
}

#[cfg(unix)]
#[tokio::test]
async fn a_unit_outliving_a_killed_daemon_does_not_hold_the_lock() {
    let workspace = workspace_with_a_worker();
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.worker@one")).await.unwrap();
    daemon
        .wait_for("demo.worker@one", ActiveState::Active)
        .await;
    let worker = Leftover(daemon.detail("demo.worker@one").await.pid.unwrap());
    workspace
        .wait_for_snapshot("the worker was never recorded", |snapshot| {
            (snapshot[0]["units"][0]["pid"] == worker.0).then_some(())
        })
        .await;

    unsafe {
        libc::kill(daemon.pid() as i32, libc::SIGKILL);
    }
    drop(daemon);
    assert!(is_alive(worker.0), "the unit must outlive the daemon");

    fs::remove_file(address_file(workspace.path())).unwrap();
    fs::remove_file(ws_address_file(workspace.path())).unwrap();
    let daemon = Daemon::start(&workspace).await;
    let deadline = Instant::now() + PATIENCE;
    while is_alive(worker.0) {
        assert!(Instant::now() < deadline, "the leftover was never reaped");
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_web_page_cannot_post_commands_to_the_tcp_port() {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};

    let workspace = Workspace::with_module("");
    let daemon = Daemon::start(&workspace).await;
    let address = std::fs::read_to_string(workspace.file(".lucy/run/lucyd.addr")).unwrap();
    let mut page = tokio::net::TcpStream::connect(address.trim())
        .await
        .unwrap();
    let post =
        "POST / HTTP/1.1\r\nOrigin: http://a.example\r\n\r\n{\"id\":1,\"cmd\":\"shutdown\"}\n";
    page.write_all(post.as_bytes()).await.unwrap();
    let mut answer = String::new();
    let _ = page.read_to_string(&mut answer).await;
    assert!(!answer.contains("\"id\":1"), "{answer}");
    daemon.send(lucyd_proto::Command::List).await.unwrap();
    daemon.shutdown().await;
}
