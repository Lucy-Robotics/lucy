mod support;

use lucyd_proto::{ActiveState, Command, Reply};
use support::{exec, Daemon, Workspace};

fn workspace(demo_toml: &str, inmoov_toml: &str) -> Workspace {
    let workspace = Workspace::with_module(demo_toml);
    std::fs::write(
        workspace.file("installer/modules.json"),
        r#"{"modules":[
            {"id":"demo","module_type":"core","path":"demo"},
            {"id":"so_arm101_urdf","name":"SO-ARM101","module_type":"robot","path":"robots/so_arm101_urdf"},
            {"id":"inmoov_urdf","module_type":"robot","path":"robots/inmoov_urdf"},
            {"id":"gazebo","module_type":"backend","path":"backends/gazebo"}
        ]}"#,
    )
    .unwrap();
    std::fs::create_dir_all(workspace.file(".lucy")).unwrap();
    std::fs::write(
        workspace.file(".lucy/installed.json"),
        r#"{"modules":["demo","so_arm101_urdf","inmoov_urdf"]}"#,
    )
    .unwrap();
    for (robot, toml) in [("so_arm101_urdf", ""), ("inmoov_urdf", inmoov_toml)] {
        let dir = workspace.file(&format!("robots/{robot}"));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("module.toml"), toml).unwrap();
    }
    workspace
}

fn demo_toml() -> String {
    format!(
        r#"
[units."worker@"]
type = "service"
exec = {worker}

[units."full@"]
type = "target"
requires = ["demo.worker@%i", "?%a.robot@%i"]
wants = ["?nowhere.panel"]

[units."full@".arg]
kind = "module"
module_type = "robot"

[units."sim@"]
type = "target"
requires = ["gazebo.robot@%i"]
"#,
        worker = exec(&["sleep"]),
    )
}

fn inmoov_toml(bridge: &[&str]) -> String {
    let kind = if bridge[0] == "exit" {
        "oneshot"
    } else {
        "service"
    };
    format!(
        r#"
[units."bridge@"]
type = "{kind}"
exec = {bridge}

[units."robot@"]
type = "target"
requires = ["inmoov_urdf.bridge@%i"]
"#,
        bridge = exec(bridge),
    )
}

#[tokio::test]
async fn an_optional_require_is_skipped_when_the_unit_does_not_exist() {
    let workspace = workspace(&demo_toml(), &inmoov_toml(&["sleep"]));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.full@arm".into(),
            arg: Some("so_arm101_urdf".into()),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.full@arm", ActiveState::Active).await;
    let requires = daemon.detail("demo.full@arm").await.dependencies.requires;
    assert_eq!(requires, ["demo.worker@arm"]);
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_optional_require_that_exists_is_started() {
    let workspace = workspace(&demo_toml(), &inmoov_toml(&["sleep"]));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.full@arm".into(),
            arg: Some("inmoov_urdf".into()),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.full@arm", ActiveState::Active).await;
    assert_eq!(
        daemon.states.get("inmoov_urdf.bridge@arm"),
        Some(&ActiveState::Active)
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_optional_require_that_exists_fails_the_target_when_it_fails() {
    let workspace = workspace(&demo_toml(), &inmoov_toml(&["exit", "1"]));
    let mut daemon = Daemon::start(&workspace).await;
    daemon
        .send(Command::Start {
            unit: "demo.full@arm".into(),
            arg: Some("inmoov_urdf".into()),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.full@arm", ActiveState::Failed).await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn percent_a_outside_an_instance_reference_is_still_rejected() {
    let workspace = workspace(
        &format!(
            r#"
[units."worker@"]
type = "service"
exec = {worker}

[units."greedy@"]
type = "target"
requires = ["?demo.worker@%a"]
"#,
            worker = exec(&["sleep"]),
        ),
        "",
    );
    let daemon = Daemon::start(&workspace).await;
    let error = daemon
        .send(Command::Start {
            unit: "demo.greedy@arm".into(),
            arg: None,
        })
        .await
        .unwrap_err();
    assert!(
        error.contains("`%a` is not allowed in `requires`"),
        "{error}"
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_unit_needing_a_module_that_is_not_installed_is_unavailable() {
    let workspace = workspace(&demo_toml(), &inmoov_toml(&["sleep"]));
    let daemon = Daemon::start(&workspace).await;
    let error = daemon
        .send(Command::Start {
            unit: "demo.sim@arm".into(),
            arg: None,
        })
        .await
        .unwrap_err();
    assert!(
        error.contains("needs module `gazebo`, which is not installed"),
        "{error}"
    );
    let Reply::Modules { modules } = daemon.client.request(Command::List).await.unwrap() else {
        panic!("expected the modules");
    };
    let unavailable = |name: &str| {
        modules
            .iter()
            .flat_map(|module| &module.units)
            .find(|unit| unit.name == name)
            .unwrap()
            .unavailable
            .clone()
    };
    assert_eq!(
        unavailable("demo.sim@").as_deref(),
        Some("needs module `gazebo`, which is not installed")
    );
    assert_eq!(unavailable("demo.full@"), None);
    daemon.shutdown().await;
}

#[test]
fn check_ignores_units_whose_module_is_not_installed() {
    let workspace = workspace(&demo_toml(), &inmoov_toml(&["sleep"]));
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_lucyd"))
        .arg("--workspace")
        .arg(workspace.path())
        .arg("check")
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}{}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
}

#[tokio::test]
async fn list_carries_the_name_a_module_gives_itself() {
    let workspace = workspace("", "");
    let daemon = Daemon::start(&workspace).await;
    let Reply::Modules { modules } = daemon.client.request(Command::List).await.unwrap() else {
        panic!("expected the modules");
    };
    let name = |id: &str| {
        let module = modules.iter().find(|module| module.id == id).unwrap();
        module.name.as_deref()
    };
    assert_eq!(name("so_arm101_urdf"), Some("SO-ARM101"));
    assert_eq!(name("inmoov_urdf"), None);
    daemon.shutdown().await;
}
