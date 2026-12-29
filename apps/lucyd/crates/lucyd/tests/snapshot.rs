mod support;

use std::fs::{self, File};
use std::path::PathBuf;
use std::time::{Duration, Instant};

use lucyd_proto::address::{address_file, runtime_dir, ws_address_file};
use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, Daemon, Workspace, PATIENCE};

const RECORDED: &str = r#"[{"instance":"one","units":[{"name":"demo.worker@one"}]}]"#;

struct Runtime {
    workspace: Workspace,
    snapshot: PathBuf,
    set_aside: PathBuf,
    stderr: PathBuf,
}

impl Runtime {
    fn new() -> Runtime {
        let workspace = Workspace::with_module(&format!(
            "[units.\"worker@\"]\ntype = \"service\"\nexec = {}\n",
            exec(&["sleep"]),
        ));
        let dir = runtime_dir(workspace.path());
        fs::create_dir_all(&dir).unwrap();
        Runtime {
            snapshot: dir.join("instances.json"),
            set_aside: dir.join("instances.json.invalid"),
            stderr: workspace.file("stderr.txt"),
            workspace,
        }
    }

    async fn start(&self) -> Daemon {
        let headless =
            Daemon::spawn_with_stderr(&self.workspace, File::create(&self.stderr).unwrap());
        Daemon::attach(headless, &self.workspace).await
    }

    fn logged(&self, text: &str) -> usize {
        fs::read_to_string(&self.stderr)
            .unwrap()
            .matches(text)
            .count()
    }

    async fn assert_sets_aside(&self, content: &[u8]) {
        fs::write(&self.snapshot, content).unwrap();
        let daemon = self.start().await;
        let reply = daemon.client.request(Command::Instances).await.unwrap();
        assert!(matches!(reply, Reply::Instances { instances } if instances.is_empty()));
        assert_eq!(
            daemon.detail("demo.worker@one").await.summary.state,
            ActiveState::Inactive
        );
        daemon.shutdown().await;
        assert!(self.set_aside.exists(), "the invalid snapshot was lost");
        assert_eq!(fs::read(&self.set_aside).unwrap(), content);
        assert_eq!(self.logged("instances.json.invalid"), 1);
    }

    async fn assert_refuses_to_start(&self) {
        let mut daemon =
            Daemon::spawn_with_stderr(&self.workspace, File::create(&self.stderr).unwrap());
        let status = daemon.wait_exit("lucyd started without its snapshot").await;
        assert!(!status.success());
        assert!(self.logged(self.snapshot.to_str().unwrap()) > 0);
        assert!(!address_file(self.workspace.path()).exists());
        assert!(!ws_address_file(self.workspace.path()).exists());
    }
}

async fn let_it_tick(daemon: &Daemon) {
    for _ in 0..3 {
        daemon.client.request(Command::Instances).await.unwrap();
    }
}

#[tokio::test]
async fn a_cut_snapshot_is_set_aside_and_nothing_is_relaunched() {
    let runtime = Runtime::new();
    runtime
        .assert_sets_aside(&RECORDED.as_bytes()[..RECORDED.len() - 5])
        .await;
}

#[tokio::test]
async fn a_snapshot_that_is_not_text_is_set_aside_and_nothing_is_relaunched() {
    let runtime = Runtime::new();
    runtime
        .assert_sets_aside(b"[{\"instance\":\"\xff\xfe")
        .await;
}

#[tokio::test]
async fn a_newly_invalid_snapshot_replaces_the_one_set_aside_before() {
    let runtime = Runtime::new();
    fs::write(&runtime.set_aside, "older").unwrap();
    runtime.assert_sets_aside(b"newer").await;
}

#[tokio::test]
async fn a_snapshot_that_cannot_be_read_stops_the_start() {
    let runtime = Runtime::new();
    fs::create_dir(&runtime.snapshot).unwrap();
    let inside = runtime.snapshot.join("kept");
    fs::write(&inside, "kept").unwrap();
    runtime.assert_refuses_to_start().await;
    assert_eq!(fs::read(&inside).unwrap(), b"kept");
}

#[tokio::test]
async fn an_invalid_snapshot_that_cannot_be_set_aside_stops_the_start() {
    let runtime = Runtime::new();
    fs::write(&runtime.snapshot, "invalid").unwrap();
    fs::create_dir(&runtime.set_aside).unwrap();
    runtime.assert_refuses_to_start().await;
    assert_eq!(fs::read(&runtime.snapshot).unwrap(), b"invalid");
}

#[tokio::test]
async fn a_series_of_failed_snapshot_writes_is_logged_once() {
    const FAILURE: &str = "cannot write the snapshot";
    let runtime = Runtime::new();
    let blocker = runtime.snapshot.with_extension("json.tmp");
    fs::create_dir(&blocker).unwrap();
    let daemon = runtime.start().await;
    let_it_tick(&daemon).await;
    assert_eq!(runtime.logged(FAILURE), 1);

    fs::remove_dir(&blocker).unwrap();
    let_it_tick(&daemon).await;
    assert!(runtime.snapshot.exists());
    let deadline = Instant::now() + PATIENCE;
    while fs::create_dir(&blocker).is_err() {
        assert!(Instant::now() < deadline, "the write never finished");
        tokio::time::sleep(Duration::from_millis(5)).await;
    }
    let_it_tick(&daemon).await;
    assert_eq!(runtime.logged(FAILURE), 2);
    daemon.shutdown().await;
}
