mod support;

use lucyd_proto::{ActiveState, Command};
use support::{exec, start, Daemon, Workspace};

fn backends_toml() -> String {
    format!(
        r#"
[tags.robot]
exclusive = true

[units."worker@"]
type = "service"
exec = {worker}

[units."mock_stack@"]
type = "target"
slots = ["backend"]
requires = ["demo.worker@%i"]

[units."mock_robot@"]
type = "target"
requires = ["demo.mock_stack@%i"]

[units."hardware_stack@"]
type = "target"
slots = ["backend"]
requires = ["demo.worker@%i"]

[units."hardware_robot@"]
type = "target"
requires = ["demo.hardware_stack@%i"]

[units."arm_robot@"]
type = "target"
requires = ["demo.hardware_robot@%i"]

[units."wrap_mock@"]
type = "target"
tags = ["robot"]
requires = ["demo.mock_robot@%i"]

[units."wrap_hardware@"]
type = "target"
tags = ["robot"]
requires = ["demo.hardware_robot@%i"]
"#,
        worker = exec(&["sleep"]),
    )
}

async fn running_mock(workspace: &Workspace) -> Daemon {
    let mut daemon = Daemon::start(workspace).await;
    daemon.send(start("demo.wrap_mock@arm")).await.unwrap();
    daemon
        .wait_for("demo.wrap_mock@arm", ActiveState::Active)
        .await;
    daemon
}

#[tokio::test]
async fn a_held_slot_refuses_another_backend_started_directly() {
    let workspace = Workspace::with_module(&backends_toml());
    let daemon = running_mock(&workspace).await;

    for unit in ["demo.arm_robot@arm", "demo.hardware_robot@arm"] {
        let error = daemon.send(start(unit)).await.unwrap_err();
        assert!(
            error.contains("demo.mock_stack@arm runs in instance `arm`")
                && error.contains("slot `backend` is exclusive"),
            "{error}"
        );
    }
    daemon.send(start("demo.arm_robot@other")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_tag_conflict_is_reported_before_a_slot_conflict() {
    let workspace = Workspace::with_module(&backends_toml());
    let daemon = running_mock(&workspace).await;
    let error = daemon
        .send(start("demo.wrap_hardware@arm"))
        .await
        .unwrap_err();
    assert!(
        error.contains("demo.wrap_mock@arm runs in instance `arm`")
            && error.contains("tag `robot` is exclusive"),
        "{error}"
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn starting_a_part_of_the_running_backend_is_allowed() {
    let workspace = Workspace::with_module(&backends_toml());
    let daemon = running_mock(&workspace).await;
    daemon.send(start("demo.mock_robot@arm")).await.unwrap();
    daemon.send(start("demo.mock_stack@arm")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn stopping_the_backend_frees_its_slot() {
    let workspace = Workspace::with_module(&backends_toml());
    let mut daemon = running_mock(&workspace).await;
    daemon
        .send(Command::Stop {
            unit: "demo.wrap_mock@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.mock_stack@arm", ActiveState::Inactive)
        .await;
    daemon.send(start("demo.arm_robot@arm")).await.unwrap();
    daemon.shutdown().await;
}
