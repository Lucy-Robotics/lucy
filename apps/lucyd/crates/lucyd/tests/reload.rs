mod support;

use lucyd::registry::Registry;
use lucyd_proto::{ActiveState, Command};
use support::{exec, start, Daemon, Workspace, TEST_UNIT};

const EVERY_MODULE: &[(&str, &str)] = &[
    ("demo", "core"),
    ("arm", "robot"),
    ("hand", "robot"),
    ("pad", "addon"),
];

fn install(workspace: &Workspace, modules: &[&str]) {
    let installed = serde_json::json!({ "modules": modules, "environment": "local" });
    std::fs::create_dir_all(workspace.file(".lucy")).unwrap();
    std::fs::write(
        workspace.file(".lucy/installed.json"),
        installed.to_string(),
    )
    .unwrap();
}

fn workspace(modules: &[&str]) -> Workspace {
    let sleep = exec(&["sleep"]);
    let workspace = Workspace::with_module(&format!(
        r#"
[units."addons@"]
type = "target"

[units."robot@"]
type = "target"
requires = ["demo.motor@%i"]
wants = ["demo.addons@%i", "demo.api@%i"]

[[units."robot@".args]]
name = "robot"
kind = "module"
module_type = "robot"

[units."real@"]
type = "target"
requires = ["demo.robot@%i"]
relaunch = false

[units."motor@"]
type = "service"
exec = {sleep}

[units."api@"]
type = "service"
exec = {sleep}
restart_on = ["addon"]

[units."remove@"]
type = "oneshot"
exec = {sleep}

[[units."remove@".args]]
name = "module"
kind = "catalog-module"
"#
    ));
    let catalog: Vec<_> = EVERY_MODULE
        .iter()
        .map(|(id, module_type)| {
            serde_json::json!({ "id": id, "module_type": module_type, "path": id })
        })
        .collect();
    std::fs::write(
        workspace.file("installer/modules.json"),
        serde_json::json!({ "modules": catalog }).to_string(),
    )
    .unwrap();
    for (id, _) in &EVERY_MODULE[1..] {
        std::fs::create_dir_all(workspace.file(id)).unwrap();
        std::fs::write(workspace.file(id).join("module.toml"), "").unwrap();
    }
    std::fs::write(
        workspace.file("pad/module.toml"),
        format!(
            r#"
[units."joy@"]
type = "service"
exec = {}
wanted_by = ["demo.addons@%i"]
"#,
            exec(&["print-env", "LUCY_ARG1", "FRESH"])
        ),
    )
    .unwrap();
    install(&workspace, modules);
    workspace
}

async fn running(workspace: &Workspace, robot: &str) -> Daemon {
    let mut daemon = Daemon::start(workspace).await;
    daemon
        .send(start(&format!("demo.robot@{robot}")))
        .await
        .unwrap();
    daemon
        .wait_for(&format!("demo.robot@{robot}"), ActiveState::Active)
        .await;
    daemon
        .wait_for(&format!("demo.api@{robot}"), ActiveState::Active)
        .await;
    daemon
}

async fn pid(daemon: &Daemon, unit: &str) -> Option<u32> {
    daemon.detail(unit).await.pid
}

#[tokio::test]
async fn an_added_addon_joins_the_running_robot_and_restarts_only_its_readers() {
    let workspace = workspace(&["demo", "arm"]);
    let mut daemon = running(&workspace, "arm").await;
    let motor = pid(&daemon, "demo.motor@arm").await;
    let api = pid(&daemon, "demo.api@arm").await;

    install(&workspace, &["demo", "arm", "pad"]);
    daemon.send(Command::Reload).await.unwrap();
    daemon.wait_for("pad.joy@arm", ActiveState::Active).await;
    daemon
        .wait_for("demo.api@arm", ActiveState::Deactivating)
        .await;
    daemon.wait_for("demo.api@arm", ActiveState::Active).await;

    daemon.wait_for_log("pad.joy@arm", "LUCY_ARG1=arm").await;
    assert_eq!(pid(&daemon, "demo.motor@arm").await, motor);
    assert_ne!(pid(&daemon, "demo.api@arm").await, api);
    daemon.shutdown().await;
}

/// Adds `pad` to the running arm as a module of the user, with `manifest` when it is given.
async fn add_a_module_of_the_user(workspace: &Workspace, daemon: &Daemon, manifest: Option<&str>) {
    let catalog = std::fs::read_to_string(workspace.file("installer/modules.json")).unwrap();
    let mut catalog: serde_json::Value = serde_json::from_str(&catalog).unwrap();
    catalog["modules"][3]["user"] = true.into();
    std::fs::write(
        workspace.file("installer/modules.json"),
        catalog.to_string(),
    )
    .unwrap();
    if let Some(manifest) = manifest {
        std::fs::write(workspace.file("pad/module.toml"), manifest).unwrap();
    }
    install(workspace, &["demo", "arm", "pad"]);
    daemon.send(Command::Reload).await.unwrap();
}

#[tokio::test]
async fn a_new_program_of_the_user_waits_for_the_next_start_of_a_real_robot() {
    let workspace = workspace(&["demo", "arm"]);
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.real@arm")).await.unwrap();
    daemon.wait_for("demo.api@arm", ActiveState::Active).await;

    for _ in 0..2 {
        add_a_module_of_the_user(&workspace, &daemon, None).await;
        assert_eq!(pid(&daemon, "pad.joy@arm").await, None);
    }

    for unit in ["demo.real@arm", "demo.addons@arm", "demo.motor@arm"] {
        let unit = unit.to_string();
        daemon.send(Command::Stop { unit }).await.unwrap();
    }
    daemon
        .wait_for("demo.motor@arm", ActiveState::Inactive)
        .await;
    daemon.send(start("demo.real@arm")).await.unwrap();
    daemon.wait_for("pad.joy@arm", ActiveState::Active).await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_module_of_the_user_that_lucyd_cannot_read_is_left_out() {
    let workspace = workspace(&["demo", "arm"]);
    let mut daemon = running(&workspace, "arm").await;
    let typo = "[units.wave]\ntype = \"service\"\nexce = [\"wave\"]\n";
    add_a_module_of_the_user(&workspace, &daemon, Some(typo)).await;
    let problems = Registry::load(workspace.path()).unwrap().check();
    assert!(problems.iter().any(|problem| problem.contains("`exce`")));
    daemon.wait_for("demo.motor@arm", ActiveState::Active).await;
    daemon.shutdown().await;
}

/// Reloads with what the user left of `pad`: nothing, or a manifest lucyd cannot read.
async fn lose_the_module_of_the_user(workspace: &Workspace, daemon: &Daemon, deleted: bool) {
    if !deleted {
        add_a_module_of_the_user(workspace, daemon, Some("[units.")).await;
        return;
    }
    let catalog = std::fs::read_to_string(workspace.file("installer/modules.json")).unwrap();
    let mut catalog: serde_json::Value = serde_json::from_str(&catalog).unwrap();
    catalog["modules"].as_array_mut().unwrap().remove(3);
    std::fs::write(
        workspace.file("installer/modules.json"),
        catalog.to_string(),
    )
    .unwrap();
    install(workspace, &["demo", "arm"]);
    daemon.send(Command::Reload).await.unwrap();
}

#[tokio::test]
async fn a_program_the_user_deletes_or_breaks_stops_and_the_robot_keeps_running() {
    for deleted in [true, false] {
        let workspace = workspace(&["demo", "arm"]);
        let mut daemon = running(&workspace, "arm").await;
        add_a_module_of_the_user(&workspace, &daemon, None).await;
        daemon.wait_for("pad.joy@arm", ActiveState::Active).await;
        let motor = pid(&daemon, "demo.motor@arm").await;

        lose_the_module_of_the_user(&workspace, &daemon, deleted).await;
        daemon.wait_for("pad.joy@arm", ActiveState::Inactive).await;

        assert_eq!(pid(&daemon, "demo.motor@arm").await, motor);
        daemon.shutdown().await;
    }
}

#[tokio::test]
async fn a_typo_in_a_robot_of_the_user_leaves_its_running_units_alone() {
    let workspace = workspace(&["demo", "arm"]);
    let catalog = std::fs::read_to_string(workspace.file("installer/modules.json")).unwrap();
    std::fs::write(
        workspace.file("installer/modules.json"),
        catalog.replace("addon", "robot"),
    )
    .unwrap();
    let mut daemon = running(&workspace, "arm").await;
    add_a_module_of_the_user(&workspace, &daemon, None).await;
    daemon.wait_for("pad.joy@arm", ActiveState::Active).await;
    let joy = pid(&daemon, "pad.joy@arm").await;

    for _ in 0..2 {
        lose_the_module_of_the_user(&workspace, &daemon, false).await;
        let unit = daemon.detail("pad.joy@arm").await;
        assert_eq!((unit.pid, unit.summary.job), (joy, None));
    }
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_module_of_the_user_joins_and_leaves_the_running_robot() {
    let workspace = workspace(&["demo", "arm"]);
    let mut daemon = running(&workspace, "arm").await;
    let folder = workspace.file("my_wave");
    std::fs::create_dir_all(&folder).unwrap();
    std::fs::copy(
        workspace.file("pad/module.toml"),
        folder.join("module.toml"),
    )
    .unwrap();
    let installed = serde_json::json!({
        "modules": ["demo", "arm", "my_wave"],
        "user": [{ "id": "my_wave", "module_type": "addon", "path": "my_wave", "user": true }],
    });
    std::fs::write(
        workspace.file(".lucy/installed.json"),
        installed.to_string(),
    )
    .unwrap();
    daemon.send(Command::Reload).await.unwrap();
    daemon
        .wait_for("my_wave.joy@arm", ActiveState::Active)
        .await;
    let motor = pid(&daemon, "demo.motor@arm").await;

    // Not the folder: Windows keeps the working directory of a running program.
    std::fs::remove_file(folder.join("module.toml")).unwrap();
    install(&workspace, &["demo", "arm"]);
    daemon.send(Command::Reload).await.unwrap();
    daemon
        .wait_for("my_wave.joy@arm", ActiveState::Inactive)
        .await;
    assert_eq!(pid(&daemon, "demo.motor@arm").await, motor);
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_robot_of_the_user_keeps_running_while_its_module_cannot_be_read() {
    let workspace = workspace(&["demo", "arm"]);
    let installed = serde_json::json!({
        "modules": ["demo", "arm", "my_arm"],
        "user": [{ "id": "my_arm", "module_type": "robot", "path": "my_arm", "user": true }],
    });
    std::fs::create_dir_all(workspace.file("my_arm")).unwrap();
    std::fs::write(workspace.file("my_arm/module.toml"), "").unwrap();
    std::fs::write(
        workspace.file(".lucy/installed.json"),
        installed.to_string(),
    )
    .unwrap();
    let daemon = running(&workspace, "my_arm").await;
    let motor = pid(&daemon, "demo.motor@my_arm").await;

    install(&workspace, &["demo", "arm"]);
    daemon.send(Command::Reload).await.unwrap();

    let after = daemon.detail("demo.motor@my_arm").await;
    assert_eq!(
        (after.pid, after.summary.state),
        (motor, ActiveState::Active)
    );
    assert!(after.summary.job.is_none());
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_added_robot_starts_without_touching_the_running_one() {
    let workspace = workspace(&["demo", "arm"]);
    let mut daemon = running(&workspace, "arm").await;
    let motor = pid(&daemon, "demo.motor@arm").await;
    let api = pid(&daemon, "demo.api@arm").await;
    assert!(daemon.send(start("demo.robot@hand")).await.is_err());

    install(&workspace, &["demo", "arm", "hand"]);
    daemon.send(Command::Reload).await.unwrap();
    daemon.send(start("demo.robot@hand")).await.unwrap();
    daemon
        .wait_for("demo.robot@hand", ActiveState::Active)
        .await;

    assert_eq!(pid(&daemon, "demo.motor@arm").await, motor);
    assert_eq!(pid(&daemon, "demo.api@arm").await, api);
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_removed_addon_stops_and_the_robot_keeps_running() {
    let workspace = workspace(&["demo", "arm", "pad"]);
    let mut daemon = running(&workspace, "arm").await;
    daemon.wait_for("pad.joy@arm", ActiveState::Active).await;
    let motor = pid(&daemon, "demo.motor@arm").await;

    install(&workspace, &["demo", "arm"]);
    daemon.send(Command::Reload).await.unwrap();
    daemon.wait_for("pad.joy@arm", ActiveState::Inactive).await;

    assert_eq!(pid(&daemon, "demo.motor@arm").await, motor);
    let robot = daemon.detail("demo.robot@arm").await;
    assert_eq!(robot.summary.state, ActiveState::Active);
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_removed_robot_stops_and_the_other_keeps_running() {
    let workspace = workspace(&["demo", "arm", "hand"]);
    let mut daemon = running(&workspace, "arm").await;
    daemon.send(start("demo.robot@hand")).await.unwrap();
    daemon
        .wait_for("demo.robot@hand", ActiveState::Active)
        .await;
    let motor = pid(&daemon, "demo.motor@arm").await;

    install(&workspace, &["demo", "arm"]);
    daemon.send(Command::Reload).await.unwrap();
    for unit in ["demo.robot@hand", "demo.motor@hand", "demo.api@hand"] {
        daemon.wait_for(unit, ActiveState::Inactive).await;
    }

    assert_eq!(pid(&daemon, "demo.motor@arm").await, motor);
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_robot_removed_with_an_addon_stops_for_good() {
    let workspace = workspace(&["demo", "arm", "pad"]);
    let mut daemon = running(&workspace, "arm").await;

    install(&workspace, &["demo"]);
    daemon.send(Command::Reload).await.unwrap();
    daemon
        .wait_for("demo.robot@arm", ActiveState::Inactive)
        .await;
    daemon.wait_for("demo.api@arm", ActiveState::Inactive).await;

    let api = daemon.detail("demo.api@arm").await;
    assert_eq!(api.summary.state, ActiveState::Inactive);
    assert_eq!(api.summary.job, None);
    daemon.shutdown().await;
}

#[tokio::test]
async fn the_unit_that_removes_a_module_survives_the_reload_it_asks_for() {
    let workspace = workspace(&["demo", "arm", "pad"]);
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.remove@pad")).await.unwrap();
    daemon
        .wait_for("demo.remove@pad", ActiveState::Activating)
        .await;

    install(&workspace, &["demo", "arm"]);
    daemon.send(Command::Reload).await.unwrap();

    let remove = daemon.detail("demo.remove@pad").await;
    assert_eq!(remove.summary.state, ActiveState::Activating);
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_unit_stopped_by_hand_stays_stopped_after_a_reload() {
    let workspace = workspace(&["demo", "arm", "pad"]);
    let mut daemon = running(&workspace, "arm").await;
    daemon.wait_for("pad.joy@arm", ActiveState::Active).await;
    let unit = "pad.joy@arm".to_string();
    daemon.send(Command::Stop { unit }).await.unwrap();
    daemon.wait_for("pad.joy@arm", ActiveState::Inactive).await;

    install(&workspace, &["demo", "arm", "hand", "pad"]);
    daemon.send(Command::Reload).await.unwrap();
    daemon.send(start("demo.robot@hand")).await.unwrap();
    daemon.wait_for("pad.joy@hand", ActiveState::Active).await;

    let joy = daemon.detail("pad.joy@arm").await;
    assert_eq!(joy.summary.state, ActiveState::Inactive);
    daemon.shutdown().await;
}

#[tokio::test]
async fn units_started_after_a_reload_get_the_new_pixi_environment() {
    reload_gets_the_new_environment_of("pixi.toml").await;
}

#[tokio::test]
async fn units_started_after_a_reload_get_the_new_environment_of_the_packages() {
    reload_gets_the_new_environment_of(".lucy/packages/pixi.toml").await;
}

async fn reload_gets_the_new_environment_of(manifest: &str) {
    let workspace = workspace(&["demo", "arm"]);
    let manifest = workspace.file(manifest);
    std::fs::create_dir_all(manifest.parent().unwrap()).unwrap();
    std::fs::write(manifest, "").unwrap();
    let headless = Daemon::spawn_with_env(&workspace, &[("PIXI_EXE", TEST_UNIT)]);
    let mut daemon = Daemon::attach(headless, &workspace).await;
    daemon.send(start("demo.robot@arm")).await.unwrap();
    daemon.wait_for("demo.robot@arm", ActiveState::Active).await;

    install(&workspace, &["demo", "arm", "pad"]);
    let refused = daemon.send(Command::Reload).await.unwrap_err();
    assert!(refused.contains("no activation"), "{refused}");
    assert!(daemon.send(start("pad.joy@arm")).await.is_err());

    std::fs::write(
        workspace.file("activation.json"),
        r#"{"environment_variables":{"FRESH":"yes"}}"#,
    )
    .unwrap();
    daemon.send(Command::Reload).await.unwrap();
    daemon.wait_for_log("pad.joy@arm", "FRESH=yes").await;
    daemon.shutdown().await;
}
