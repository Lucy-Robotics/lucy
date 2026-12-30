mod support;

use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, Daemon, Workspace};

/// Workspace with a `demo` core module plus an installed robot module, so instance
/// arguments can be validated against `[[units."x@".args]] kind = "module"`.
fn robot_workspace(units_toml: &str) -> Workspace {
    let workspace = Workspace::with_module(units_toml);
    let catalog = workspace.file("installer/modules.json");
    std::fs::write(
        &catalog,
        r#"{"modules":[
            {"id":"demo","module_type":"core","path":"demo"},
            {"id":"so_arm101_urdf","name":"SO-ARM101","module_type":"robot","path":"robots/so_arm101_urdf"},
            {"id":"inmoov_urdf","module_type":"robot","path":"robots/inmoov_urdf"}
        ]}"#,
    )
    .unwrap();
    for robot in ["so_arm101_urdf", "inmoov_urdf"] {
        let robot_dir = workspace.file(&format!("robots/{robot}"));
        std::fs::create_dir_all(&robot_dir).unwrap();
        std::fs::write(robot_dir.join("module.toml"), "").unwrap();
    }
    workspace
}

fn template_toml() -> String {
    format!(
        r#"
[units."worker@"]
type = "service"
exec = {worker}

[units."other@"]
type = "service"
exec = {other}

[units."robot@"]
type = "target"
requires = ["demo.worker@%i"]

[units."validated@"]
type = "target"
requires = ["demo.worker@%i"]

[[units."validated@".args]]
name = "robot"
kind = "module"
module_type = "robot"
"#,
        worker = exec(&["sleep", "%1", "%i"]),
        other = exec(&["sleep", "%1", "%i"]),
    )
}

async fn exec_of(daemon: &Daemon, unit: &str) -> Vec<String> {
    daemon.detail(unit).await.exec
}

#[tokio::test]
async fn the_module_list_carries_the_names_of_the_catalog() {
    let workspace = robot_workspace(&template_toml());
    let daemon = Daemon::start(&workspace).await;
    let Reply::Modules { modules } = daemon.client.request(Command::List).await.unwrap() else {
        panic!("list did not answer with the modules");
    };
    let name = |id: &str| modules.iter().find(|m| m.id == id).unwrap().name.clone();
    assert_eq!(name("so_arm101_urdf"), Some("SO-ARM101".into()));
    assert_eq!(name("inmoov_urdf"), None);
    daemon.shutdown().await;
}

#[tokio::test]
async fn argument_expands_as_percent_1_and_defaults_to_the_instance() {
    let workspace = robot_workspace(&template_toml());
    let mut daemon = Daemon::start(&workspace).await;

    // No argument: %1 falls back to %i.
    daemon
        .send(Command::Start {
            unit: "demo.worker@arm".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@arm", ActiveState::Active)
        .await;
    let exec = exec_of(&daemon, "demo.worker@arm").await;
    assert!(exec.iter().any(|part| part == "arm"), "exec: {exec:?}");

    // Explicit argument: %1 is the argument, %i stays the instance.
    daemon
        .send(Command::Start {
            unit: "demo.other@leg".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.other@leg", ActiveState::Active).await;
    let exec = exec_of(&daemon, "demo.other@leg").await;
    assert!(
        exec.iter().any(|part| part == "so_arm101_urdf"),
        "exec: {exec:?}"
    );
    assert!(exec.iter().any(|part| part == "leg"), "exec: {exec:?}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_conflicting_argument_on_a_running_instance_is_refused() {
    let workspace = robot_workspace(&template_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.worker@arm".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@arm", ActiveState::Active)
        .await;

    // Same instance, different argument: refused while the instance runs.
    let error = daemon
        .send(Command::Start {
            unit: "demo.other@arm".into(),
            args: vec!["inmoov_urdf".into()],
        })
        .await
        .unwrap_err();
    assert!(
        error.contains("already running with argument `so_arm101_urdf`"),
        "{error}"
    );

    // Same instance, same argument: accepted.
    daemon
        .send(Command::Start {
            unit: "demo.other@arm".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.other@arm", ActiveState::Active).await;

    // No argument: reuses the recorded one, not refused.
    daemon
        .send(Command::Start {
            unit: "demo.robot@arm".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.robot@arm", ActiveState::Active).await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn conflicting_argument_is_refused_while_the_instance_runs() {
    let workspace = robot_workspace(&template_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.worker@arm".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@arm", ActiveState::Active)
        .await;

    // Same instance, other unit, no argument: reuses the recorded argument.
    daemon
        .send(Command::Start {
            unit: "demo.other@arm".into(),
            args: vec![],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.other@arm", ActiveState::Active).await;
    let exec = exec_of(&daemon, "demo.other@arm").await;
    assert!(
        exec.iter().any(|part| part == "so_arm101_urdf"),
        "recorded argument must be reused: {exec:?}"
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn argument_is_validated_against_the_template_declaration() {
    let workspace = robot_workspace(&template_toml());
    let mut daemon = Daemon::start(&workspace).await;

    // Not an installed module.
    let error = daemon
        .send(Command::Start {
            unit: "demo.validated@arm".into(),
            args: vec!["nope".into()],
        })
        .await
        .unwrap_err();
    assert!(error.contains("not an installed module"), "{error}");

    // Installed, but not a robot module.
    let error = daemon
        .send(Command::Start {
            unit: "demo.validated@arm".into(),
            args: vec!["demo".into()],
        })
        .await
        .unwrap_err();
    assert!(error.contains("expected type `robot`"), "{error}");

    // A robot module is accepted.
    daemon
        .send(Command::Start {
            unit: "demo.validated@arm".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.validated@arm", ActiveState::Active)
        .await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_catalog_module_argument_names_modules_that_may_not_be_installed() {
    let workspace = robot_workspace(
        r#"
[units."change@"]
type = "target"

[[units."change@".args]]
name = "modules"
kind = "catalog-module"
"#,
    );
    let installed = workspace.file(".lucy/installed.json");
    std::fs::create_dir_all(installed.parent().unwrap()).unwrap();
    std::fs::write(&installed, r#"{"modules":["demo","so_arm101_urdf"]}"#).unwrap();
    let mut daemon = Daemon::start(&workspace).await;

    let error = daemon
        .send(Command::Start {
            unit: "demo.change@".into(),
            args: vec!["inmoov_urdf+nope".into()],
        })
        .await
        .unwrap_err();
    assert!(
        error.contains("`nope` is not a module of the catalog"),
        "{error}"
    );

    // The first is in the catalog, not installed.
    daemon
        .send(Command::Start {
            unit: "demo.change@".into(),
            args: vec!["inmoov_urdf+-so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon
        .wait_for(
            "demo.change@inmoov_urdf+-so_arm101_urdf",
            ActiveState::Active,
        )
        .await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn argument_on_a_plain_unit_and_traversal_instance_are_refused() {
    let workspace = robot_workspace(&template_toml());
    let daemon = Daemon::start(&workspace).await;

    let error = daemon
        .send(Command::Start {
            unit: "demo.plain".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap_err();
    assert!(error.contains("takes no argument"), "{error}");

    let error = daemon
        .send(Command::Start {
            unit: "demo.worker@..".into(),
            args: vec![],
        })
        .await
        .unwrap_err();
    assert!(error.contains("not a safe instance name"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn percent_1_in_a_relation_field_is_rejected() {
    let workspace = robot_workspace(&format!(
        r#"
[units."worker@"]
type = "service"
exec = {worker}

[units."greedy@"]
type = "target"
requires = ["demo.worker@%1"]
"#,
        worker = exec(&["sleep"]),
    ));
    let daemon = Daemon::start(&workspace).await;
    let error = daemon
        .send(Command::Start {
            unit: "demo.greedy@arm".into(),
            args: vec![],
        })
        .await
        .unwrap_err();
    assert!(
        error.contains("`%1` is not allowed in `requires`"),
        "{error}"
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn argument_survives_reload_and_restart_of_a_down_unit() {
    let workspace = robot_workspace(&template_toml());
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.worker@arm".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon
        .send(Command::Start {
            unit: "demo.other@arm".into(),
            args: vec![], // records under the same instance
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@arm", ActiveState::Active)
        .await;
    daemon.wait_for("demo.other@arm", ActiveState::Active).await;

    // Stop one unit: the instance entry stays because demo.other@arm is still up.
    daemon
        .send(Command::Stop {
            unit: "demo.worker@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@arm", ActiveState::Inactive)
        .await;

    // Reload rebuilds the idle unit from its bare name: the argument must be reapplied.
    daemon.send(Command::Reload).await.unwrap();
    let exec = exec_of(&daemon, "demo.worker@arm").await;
    assert!(
        exec.iter().any(|part| part == "so_arm101_urdf"),
        "reload must keep the argument: {exec:?}"
    );

    // Restart of the down unit goes through start(key, None): same reuse.
    daemon
        .send(Command::Restart {
            unit: "demo.worker@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.worker@arm", ActiveState::Active)
        .await;
    let exec = exec_of(&daemon, "demo.worker@arm").await;
    assert!(
        exec.iter().any(|part| part == "so_arm101_urdf"),
        "restart must keep the argument: {exec:?}"
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn restarting_a_stopped_instance_asks_for_its_argument() {
    let workspace = robot_workspace(&format!(
        r#"
[units."robot@"]
type = "service"
exec = {sleep}

[[units."robot@".args]]
name = "robot"
kind = "module"
module_type = "robot"
"#,
        sleep = exec(&["sleep"]),
    ));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.robot@x".into(),
            args: vec!["so_arm101_urdf".into()],
        })
        .await
        .unwrap();
    daemon.wait_for("demo.robot@x", ActiveState::Active).await;
    daemon
        .send(Command::Stop {
            unit: "demo.robot@x".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.robot@x", ActiveState::Inactive).await;
    let result = daemon
        .send(Command::Restart {
            unit: "demo.robot@x".into(),
        })
        .await;
    let error = format!("{result:?}");
    assert!(error.contains("is stopped"), "{error}");
    daemon.shutdown().await;
}
