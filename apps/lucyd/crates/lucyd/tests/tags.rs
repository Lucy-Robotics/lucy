mod support;

use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, Daemon, Workspace};

fn demo_toml() -> String {
    format!(
        r#"
[tags.robot]
exclusive = true

[units."worker@"]
type = "service"
exec = {worker}

[units."emulator@"]
type = "target"
tags = ["robot"]
requires = ["demo.worker@%i"]

[units."emulator@".arg]
kind = "module"
module_type = "robot"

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

fn start(unit: &str) -> Command {
    Command::Start {
        unit: unit.into(),
        arg: None,
    }
}

#[tokio::test]
async fn an_exclusive_tag_refuses_a_second_unit_in_the_same_instance() {
    let workspace = Workspace::with_module(&demo_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Active)
        .await;

    let error = daemon.send(start("demo.hardware@arm")).await.unwrap_err();
    assert!(
        error.contains("demo.emulator@arm runs in instance `arm`")
            && error.contains("tag `robot` is exclusive"),
        "{error}"
    );
    daemon.send(start("demo.hardware@other")).await.unwrap();
    daemon.send(start("demo.viewer@arm")).await.unwrap();
    daemon.send(start("demo.emulator@arm")).await.unwrap();

    daemon
        .send(Command::Stop {
            unit: "demo.emulator@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Inactive)
        .await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_exclusive_tag_counts_a_unit_whose_start_is_queued() {
    let workspace = Workspace::with_module(&demo_toml());
    let daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    let error = daemon.send(start("demo.hardware@arm")).await.unwrap_err();
    assert!(error.contains("tag `robot` is exclusive"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn list_carries_the_tags_and_the_argument_type() {
    let workspace = Workspace::with_module(&demo_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Active)
        .await;
    let Reply::Modules { modules } = daemon.client.request(Command::List).await.unwrap() else {
        panic!("expected the modules");
    };
    let units = &modules[0].units;
    let unit = |name: &str| units.iter().find(|unit| unit.name == name).unwrap();
    assert_eq!(unit("demo.emulator@").tags, ["robot"]);
    assert_eq!(
        unit("demo.emulator@").arg_module_type.as_deref(),
        Some("robot")
    );
    assert_eq!(unit("demo.emulator@arm").tags, ["robot"]);
    assert_eq!(unit("demo.panel").tags, ["tools"]);
    assert!(unit("demo.worker@").tags.is_empty());
    daemon.shutdown().await;
}
