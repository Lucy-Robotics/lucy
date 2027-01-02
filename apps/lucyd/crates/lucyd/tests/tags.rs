mod support;

use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, start, Daemon, Workspace};

fn demo_toml() -> String {
    format!(
        r#"
[tags.robot]
exclusive = true

[units."worker@"]
type = "service"
exec = {worker}

[units."mock@"]
type = "target"
tags = ["robot"]
requires = ["demo.worker@%i"]

[[units."mock@".args]]
name = "robot"
kind = "module"
module_type = "core"

[units."hardware@"]
type = "target"
tags = ["robot"]
requires = ["demo.worker@%i"]

[units."viewer@"]
type = "target"
tags = ["tools"]
requires = ["demo.worker@%i"]

[units.panel]
type = "service"
tags = ["tools"]
exec = {worker}
"#,
        worker = exec(&["sleep"]),
    )
}

fn start_mock() -> Command {
    Command::Start {
        unit: "demo.mock@arm".into(),
        args: vec!["demo".into()],
    }
}

#[tokio::test]
async fn an_exclusive_tag_refuses_a_second_unit_in_the_same_instance() {
    let workspace = Workspace::with_module(&demo_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start_mock()).await.unwrap();
    daemon.wait_for("demo.mock@arm", ActiveState::Active).await;

    let error = daemon.send(start("demo.hardware@arm")).await.unwrap_err();
    assert!(
        error.contains("demo.mock@arm runs in instance `arm`")
            && error.contains("tag `robot` is exclusive"),
        "{error}"
    );
    daemon.send(start("demo.hardware@other")).await.unwrap();
    daemon.send(start("demo.viewer@arm")).await.unwrap();
    daemon.send(start_mock()).await.unwrap();

    daemon
        .send(Command::Stop {
            unit: "demo.mock@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.mock@arm", ActiveState::Inactive)
        .await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_exclusive_tag_counts_a_unit_whose_start_is_queued() {
    let workspace = Workspace::with_module(&demo_toml());
    let daemon = Daemon::start(&workspace).await;
    daemon.send(start_mock()).await.unwrap();
    let error = daemon.send(start("demo.hardware@arm")).await.unwrap_err();
    assert!(error.contains("tag `robot` is exclusive"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn list_carries_the_tags_and_the_argument_type() {
    let workspace = Workspace::with_module(&demo_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start_mock()).await.unwrap();
    daemon.wait_for("demo.mock@arm", ActiveState::Active).await;
    let Reply::Modules { modules } = daemon.client.request(Command::List).await.unwrap() else {
        panic!("expected the modules");
    };
    let units = &modules[0].units;
    let unit = |name: &str| units.iter().find(|unit| unit.name == name).unwrap();
    assert_eq!(unit("demo.mock@").tags, ["robot"]);
    assert_eq!(
        unit("demo.mock@").args[0].module_type.as_deref(),
        Some("core")
    );
    assert_eq!(unit("demo.mock@arm").tags, ["robot"]);
    assert_eq!(unit("demo.panel").tags, ["tools"]);
    assert!(unit("demo.worker@").tags.is_empty());
    daemon.shutdown().await;
}

fn backends_toml() -> String {
    format!(
        r#"
[tags.robot]
exclusive = true

[units."worker@"]
type = "service"
exec = {worker}

[units."mock_robot@"]
type = "target"
tags = ["robot"]
requires = ["demo.worker@%i"]

[units."hardware_robot@"]
type = "target"
tags = ["robot"]
requires = ["demo.worker@%i"]

[units."arm_robot@"]
type = "target"
requires = ["demo.hardware_robot@%i"]

[units."mock@"]
type = "target"
tags = ["robot"]
requires = ["demo.mock_robot@%i"]
"#,
        worker = exec(&["sleep"]),
    )
}

#[tokio::test]
async fn an_exclusive_tag_deep_in_the_closure_refuses_a_direct_robot_start() {
    let workspace = Workspace::with_module(&backends_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start_mock()).await.unwrap();
    daemon.wait_for("demo.mock@arm", ActiveState::Active).await;

    let error = daemon.send(start("demo.arm_robot@arm")).await.unwrap_err();
    assert!(error.contains("tag `robot` is exclusive"), "{error}");
    let error = daemon
        .send(start("demo.hardware_robot@arm"))
        .await
        .unwrap_err();
    assert!(error.contains("tag `robot` is exclusive"), "{error}");
    daemon.send(start("demo.arm_robot@other")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn starting_a_part_of_the_running_robot_is_allowed() {
    let workspace = Workspace::with_module(&backends_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start_mock()).await.unwrap();
    daemon.wait_for("demo.mock@arm", ActiveState::Active).await;
    daemon.send(start("demo.mock_robot@arm")).await.unwrap();
    daemon.shutdown().await;
}
