mod support;

use std::fs::{create_dir_all, File};
use std::path::Path;
use std::time::{Duration, SystemTime};

use lucyd_proto::address::runtime_dir;
use lucyd_proto::ActiveState;
use support::{exec, start, Daemon, Workspace};

const DAY: Duration = Duration::from_secs(24 * 3600);

/// `demo.node` only becomes active when its ROS logs go to `folder`.
fn node_logging_in(folder: &str, env: &str) -> String {
    format!(
        "[units.node]\ntype = \"service\"\nexec = {}\nready = {{ exec = {}, timeout = 5 }}\n{env}",
        exec(&["sleep"]),
        exec(&["env-is", "ROS_LOG_DIR", folder]),
    )
}

async fn assert_node_starts(mut daemon: Daemon) {
    daemon.send(start("demo.node")).await.unwrap();
    daemon.wait_for("demo.node", ActiveState::Active).await;
    daemon.shutdown().await;
}

fn write_module(workspace: &Workspace, units: &str) {
    std::fs::write(workspace.file("demo/module.toml"), units).unwrap();
}

fn written(path: &Path, age: Duration) {
    let file = File::create(path).unwrap();
    file.set_modified(SystemTime::now() - age).unwrap();
}

#[tokio::test]
async fn ros_programs_log_in_the_folder_of_lucy() {
    let workspace = Workspace::with_module("");
    let folder = runtime_dir(workspace.path()).join("logs").join("ros");
    write_module(
        &workspace,
        &node_logging_in(&folder.display().to_string(), ""),
    );
    assert_node_starts(Daemon::start(&workspace).await).await;
}

#[tokio::test]
async fn the_log_folder_the_user_chose_is_kept() {
    let workspace = Workspace::with_module(&node_logging_in("/chosen", ""));
    let daemon = Daemon::spawn_with_env(&workspace, &[("ROS_LOG_DIR", "/chosen")]);
    assert_node_starts(Daemon::attach(daemon, &workspace).await).await;
}

#[tokio::test]
async fn the_log_folder_of_a_unit_is_kept() {
    let units = node_logging_in("/of_the_unit", "env = { ROS_LOG_DIR = \"/of_the_unit\" }\n");
    let workspace = Workspace::with_module(&units);
    assert_node_starts(Daemon::start(&workspace).await).await;
}

#[tokio::test]
async fn a_start_removes_the_ros_logs_older_than_a_week() {
    let workspace = Workspace::with_module("");
    let logs = workspace.file(".lucy/run/logs");
    create_dir_all(logs.join("ros")).unwrap();
    written(&logs.join("ros/old.log"), 8 * DAY);
    written(&logs.join("ros/recent.log"), 6 * DAY);
    written(&logs.join("demo.node.log"), 8 * DAY);
    Daemon::start(&workspace).await.shutdown().await;
    assert!(!logs.join("ros/old.log").exists());
    assert!(logs.join("ros/recent.log").exists());
    assert!(logs.join("demo.node.log").exists());
}
