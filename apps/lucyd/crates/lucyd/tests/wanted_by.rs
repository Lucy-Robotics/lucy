mod support;

use lucyd_proto::{ActiveState, Command};
use support::{exec, start, Daemon, Workspace};

fn units(addon: &str) -> String {
    format!(
        r#"
[units."addons@"]
type = "target"

[units."robot@"]
type = "target"
wants = ["demo.addons@%i"]

{addon}
"#
    )
}

fn addon(kind: &str, wanted_by: &str, arguments: &[&str]) -> String {
    format!(
        r#"
[units."addon@"]
type = "{kind}"
exec = {exec}
wanted_by = ["{wanted_by}"]
"#,
        exec = exec(arguments),
    )
}

fn check(units: &str) -> (bool, String) {
    let workspace = Workspace::with_module(units);
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_lucyd"))
        .arg("--workspace")
        .arg(workspace.path())
        .arg("check")
        .output()
        .unwrap();
    (
        output.status.success(),
        String::from_utf8_lossy(&output.stdout).into_owned(),
    )
}

#[tokio::test]
async fn a_unit_starts_and_stops_with_the_target_it_is_wanted_by() {
    let workspace = Workspace::with_module(&units(&addon("service", "demo.addons@%i", &["sleep"])));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.robot@arm")).await.unwrap();
    daemon.wait_for("demo.addon@arm", ActiveState::Active).await;
    daemon
        .send(Command::Stop {
            unit: "demo.robot@arm".into(),
        })
        .await
        .unwrap();
    daemon
        .wait_for("demo.addon@arm", ActiveState::Inactive)
        .await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_failing_wanted_unit_does_not_fail_the_target() {
    let workspace =
        Workspace::with_module(&units(&addon("oneshot", "demo.addons@%i", &["exit", "1"])));
    let mut daemon = Daemon::start(&workspace).await;
    daemon.send(start("demo.robot@arm")).await.unwrap();
    daemon.wait_for("demo.addon@arm", ActiveState::Failed).await;
    daemon.wait_for("demo.robot@arm", ActiveState::Active).await;
    daemon.shutdown().await;
}

#[test]
fn check_rejects_an_unknown_wanted_by_target() {
    let (ok, output) = check(&units(&addon("service", "demo.nowhere@%i", &["sleep"])));
    assert!(!ok);
    assert!(output.contains("no unit `demo.nowhere@`"), "{output}");
}

#[test]
fn check_accepts_an_unknown_optional_wanted_by_target() {
    let (ok, output) = check(&units(&addon("service", "?other.addons@%i", &["sleep"])));
    assert!(ok, "{output}");
}

#[test]
fn check_rejects_wanted_by_a_unit_that_is_not_a_target() {
    let service = format!(
        "[units.\"host@\"]\ntype = \"service\"\nexec = {}\n{}",
        exec(&["sleep"]),
        addon("service", "demo.host@%i", &["sleep"]),
    );
    let (ok, output) = check(&units(&service));
    assert!(!ok);
    assert!(output.contains("is not a target"), "{output}");
}

#[test]
fn check_rejects_a_template_wanted_by_a_plain_target() {
    let target = format!(
        "[units.panel]\ntype = \"target\"\n{}",
        addon("service", "demo.panel", &["sleep"]),
    );
    let (ok, output) = check(&units(&target));
    assert!(!ok);
    assert!(output.contains("needs an `@%i` target"), "{output}");
}
