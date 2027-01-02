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

[units."emulator@"]
type = "target"
tags = ["robot"]
requires = ["demo.worker@%i"]

[[units."emulator@".args]]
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

fn start_emulator() -> Command {
    Command::Start {
        unit: "demo.emulator@arm".into(),
        args: vec!["demo".into()],
    }
}

#[tokio::test]
async fn an_exclusive_tag_refuses_a_second_unit_in_the_same_instance() {
    let workspace = Workspace::with_module(&demo_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start_emulator()).await.unwrap();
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
    daemon.send(start_emulator()).await.unwrap();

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
    daemon.send(start_emulator()).await.unwrap();
    let error = daemon.send(start("demo.hardware@arm")).await.unwrap_err();
    assert!(error.contains("tag `robot` is exclusive"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn list_carries_the_tags_and_the_argument_type() {
    let workspace = Workspace::with_module(&demo_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start_emulator()).await.unwrap();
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
        unit("demo.emulator@").args[0].module_type.as_deref(),
        Some("core")
    );
    assert_eq!(unit("demo.emulator@arm").tags, ["robot"]);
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

[units."emulator_robot@"]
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

[units."emulator@"]
type = "target"
tags = ["robot"]
requires = ["demo.emulator_robot@%i"]
"#,
        worker = exec(&["sleep"]),
    )
}

#[tokio::test]
async fn an_exclusive_tag_deep_in_the_closure_refuses_a_direct_robot_start() {
    let workspace = Workspace::with_module(&backends_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start_emulator()).await.unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Active)
        .await;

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
    daemon.send(start_emulator()).await.unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Active)
        .await;
    daemon.send(start("demo.emulator_robot@arm")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_exclusive_tag_is_held_until_the_last_process_has_stopped() {
    let workspace = Workspace::with_module(&format!(
        r#"
[tags.robot]
exclusive = true

[units."worker@"]
type = "service"
exec = {worker}
stop_timeout = 2

[units."emulator@"]
type = "target"
tags = ["robot"]
requires = ["demo.worker@%i"]

[units."hardware@"]
type = "target"
tags = ["robot"]
"#,
        worker = exec(&["ignore-term"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Active)
        .await;
    daemon.wait_for_log("demo.worker@arm", "ready").await;
    daemon
        .send(Command::Stop {
            unit: "demo.emulator@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Inactive)
        .await;

    let error = daemon.send(start("demo.hardware@arm")).await.unwrap_err();
    assert!(error.contains("demo.emulator@arm still stops"), "{error}");
    daemon
        .wait_for("demo.worker@arm", ActiveState::Inactive)
        .await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_robot_that_stopped_frees_its_tag_while_another_one_stops_their_shared_program() {
    let workspace = Workspace::with_module(&format!(
        r#"
[tags.robot]
exclusive = true

[units."shared@"]
type = "service"
exec = {sleep}

[units."driver@"]
type = "service"
exec = {stubborn}
requires = ["demo.shared@%i"]
after = ["demo.shared@%i"]
stop_timeout = 2

[units."emulator@"]
type = "target"
tags = ["robot"]
requires = ["demo.shared@%i"]

[units."hardware@"]
type = "target"
tags = ["robot"]
requires = ["demo.driver@%i"]
"#,
        sleep = exec(&["sleep"]),
        stubborn = exec(&["ignore-term"]),
    ));
    let stop = |unit: &str| Command::Stop { unit: unit.into() };
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    daemon
        .wait_for("demo.emulator@arm", ActiveState::Active)
        .await;
    daemon.send(stop("demo.emulator@arm")).await.unwrap();
    daemon
        .wait_for("demo.shared@arm", ActiveState::Inactive)
        .await;

    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon
        .wait_for("demo.hardware@arm", ActiveState::Active)
        .await;
    daemon.wait_for_log("demo.driver@arm", "ready").await;
    daemon.send(stop("demo.hardware@arm")).await.unwrap();
    daemon
        .wait_for("demo.hardware@arm", ActiveState::Inactive)
        .await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon
        .wait_for("demo.hardware@arm", ActiveState::Active)
        .await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_robot_that_failed_holds_its_tag_while_its_programs_run() {
    let workspace = Workspace::with_module(&format!(
        r#"
[tags.robot]
exclusive = true

[units."shared@"]
type = "service"
exec = {sleep}

[units."control@"]
type = "service"
exec = {sleep}

[units."calibration@"]
type = "service"
exec = {exit}
after = ["demo.control@%i"]

[units."hardware@"]
type = "target"
tags = ["robot"]
requires = ["demo.shared@%i", "demo.control@%i", "demo.calibration@%i"]

[units."emulator@"]
type = "target"
tags = ["robot"]
requires = ["demo.shared@%i"]
"#,
        sleep = exec(&["sleep"]),
        exit = exec(&["exit", "1"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon
        .wait_for("demo.hardware@arm", ActiveState::Failed)
        .await;
    assert_eq!(daemon.states["demo.control@arm"], ActiveState::Active);

    let error = daemon.send(start("demo.emulator@arm")).await.unwrap_err();
    assert!(error.contains("stop it first"), "{error}");
    daemon
        .send(Command::Stop {
            unit: "demo.hardware@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.control@arm", ActiveState::Inactive)
        .await;
    daemon
        .wait_for("demo.shared@arm", ActiveState::Inactive)
        .await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_robot_that_stopped_frees_its_tag_while_one_of_its_parts_runs_alone() {
    let workspace = Workspace::with_module(&format!(
        r#"
[tags.robot]
exclusive = true

[units."camera@"]
type = "service"
exec = {sleep}

[units."hardware@"]
type = "target"
tags = ["robot"]
wants = ["demo.camera@%i"]

[units."emulator@"]
type = "target"
tags = ["robot"]
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon
        .wait_for("demo.camera@arm", ActiveState::Active)
        .await;
    daemon
        .send(Command::Stop {
            unit: "demo.hardware@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.camera@arm", ActiveState::Inactive)
        .await;
    assert_eq!(daemon.states["demo.hardware@arm"], ActiveState::Inactive);

    daemon.send(start("demo.camera@arm")).await.unwrap();
    daemon
        .wait_for("demo.camera@arm", ActiveState::Active)
        .await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_robot_that_stopped_holds_its_tag_while_its_stack_runs_without_it() {
    let workspace = Workspace::with_module(&format!(
        r#"
[tags.robot]
exclusive = true

[units."urdf@"]
type = "oneshot"
exec = {exit}

[units."control@"]
type = "service"
exec = {sleep}
requires = ["demo.urdf@%i"]

[units."hardware@"]
type = "target"
tags = ["robot"]
wants = ["demo.control@%i"]

[units."emulator@"]
type = "target"
tags = ["robot"]
"#,
        sleep = exec(&["sleep"]),
        exit = exec(&["exit", "0"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon
        .wait_for("demo.control@arm", ActiveState::Active)
        .await;
    daemon
        .send(Command::Stop {
            unit: "demo.hardware@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.control@arm", ActiveState::Inactive)
        .await;

    daemon.send(start("demo.control@arm")).await.unwrap();
    daemon
        .wait_for("demo.control@arm", ActiveState::Active)
        .await;
    let error = daemon.send(start("demo.emulator@arm")).await.unwrap_err();
    assert!(error.contains("stop it first"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_robot_that_stopped_frees_its_tag_after_one_of_its_oneshots_ran_alone() {
    let workspace = Workspace::with_module(&format!(
        r#"
[tags.robot]
exclusive = true

[units."usb_access@"]
type = "oneshot"
exec = {exit}

[units."urdf@"]
type = "oneshot"
exec = {exit}
requires = ["demo.usb_access@%i"]
after = ["demo.usb_access@%i"]

[units."hardware@"]
type = "target"
tags = ["robot"]
requires = ["demo.urdf@%i"]

[units."emulator@"]
type = "target"
tags = ["robot"]
"#,
        exit = exec(&["exit", "0"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.hardware@arm")).await.unwrap();
    daemon
        .wait_for("demo.hardware@arm", ActiveState::Active)
        .await;
    daemon
        .send(Command::Stop {
            unit: "demo.hardware@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.usb_access@arm", ActiveState::Inactive)
        .await;

    daemon.send(start("demo.urdf@arm")).await.unwrap();
    daemon.wait_for("demo.urdf@arm", ActiveState::Active).await;
    daemon.send(start("demo.emulator@arm")).await.unwrap();
    daemon.shutdown().await;
}
