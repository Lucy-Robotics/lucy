mod support;

#[cfg(unix)]
use lucyd_proto::address::{address_file, ws_address_file};
use lucyd_proto::{ActiveState, Command, InstanceInfo, Reply};
use support::{exec, Daemon, Workspace};

const ROBOTS: [&str; 2] = ["so_arm101_urdf", "inmoov_urdf"];

/// `demo.sim@` takes a robot and a world, `demo.tool@` only a robot, `demo.free@` declares nothing.
fn units() -> String {
    format!(
        r#"
[units."sim@"]
type = "target"
instance = "%1"
requires = ["demo.server@%i"]

[[units."sim@".args]]
name = "robot"
kind = "module"
module_type = "robot"

[[units."sim@".args]]
name = "world"
kind = "file"
dir = "%w/worlds"
extension = "sdf"
default = "default"

[units."server@"]
type = "service"
exec = {show}

[units."tool@"]
type = "service"
exec = {one}

[[units."tool@".args]]
name = "robot"
kind = "module"
module_type = "robot"

[units."physics@"]
type = "service"
exec = {one}

[[units."physics@".args]]
name = "robot"
kind = "module"
module_type = "robot"
module_files = ["gazebo.yaml"]

[units."pair@"]
type = "service"
exec = {show}
instance = "%1+%2"

[[units."pair@".args]]
name = "left"
kind = "module"
module_type = "robot"

[[units."pair@".args]]
name = "right"
kind = "module"
module_type = "robot"

[units."free@"]
type = "service"
exec = {one}

[units."broken@"]
type = "target"
requires = ["demo.nowhere@%i"]

[[units."broken@".args]]
name = "robot"
kind = "module"
module_type = "robot"

[[units."broken@".args]]
name = "world"
kind = "file"
dir = "%w/worlds"
extension = "sdf"
"#,
        show = exec(&["sleep", "%1", "%2", "%i"]),
        one = exec(&["sleep", "%1", "%i"]),
    )
}

fn workspace_with(units: &str) -> Workspace {
    let workspace = Workspace::with_module(units);
    std::fs::write(
        workspace.file("installer/modules.json"),
        r#"{"modules":[
            {"id":"demo","module_type":"core","path":"demo"},
            {"id":"so_arm101_urdf","module_type":"robot","path":"robots/so_arm101_urdf"},
            {"id":"inmoov_urdf","module_type":"robot","path":"robots/inmoov_urdf"},
            {"id":"gazebo","module_type":"backend","path":"backends/gazebo"}
        ]}"#,
    )
    .unwrap();
    for robot in ROBOTS {
        let dir = workspace.file(&format!("robots/{robot}"));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("module.toml"), "").unwrap();
    }
    std::fs::create_dir_all(workspace.file(".lucy")).unwrap();
    std::fs::write(
        workspace.file(".lucy/installed.json"),
        r#"{"modules":["demo","so_arm101_urdf","inmoov_urdf"]}"#,
    )
    .unwrap();
    std::fs::create_dir_all(workspace.file("worlds")).unwrap();
    for file in ["default.sdf", "cube.sdf", "notes.txt"] {
        std::fs::write(workspace.file(&format!("worlds/{file}")), "").unwrap();
    }
    std::fs::write(workspace.file("x.sdf"), "").unwrap();
    workspace
}

fn workspace() -> Workspace {
    workspace_with(&units())
}

async fn start(daemon: &Daemon, unit: &str, args: &[&str]) -> Result<String, String> {
    let command = Command::Start {
        unit: unit.into(),
        args: args.iter().map(|arg| arg.to_string()).collect(),
    };
    match daemon.client.request(command).await {
        Ok(Reply::Started { unit }) => Ok(unit),
        Ok(other) => panic!("expected the started unit, got {other:?}"),
        Err(error) => Err(error.to_string()),
    }
}

async fn started(daemon: &mut Daemon, unit: &str, args: &[&str]) -> String {
    let name = start(daemon, unit, args).await.unwrap();
    daemon.wait_for(&name, ActiveState::Active).await;
    name
}

/// What the unit was given, without the program and its `sleep`.
async fn given(daemon: &Daemon, unit: &str) -> Vec<String> {
    daemon.detail(unit).await.exec.split_off(2)
}

async fn instances(daemon: &Daemon) -> Vec<(String, Vec<String>)> {
    match daemon.client.request(Command::Instances).await.unwrap() {
        Reply::Instances { instances } => instances
            .into_iter()
            .map(|InstanceInfo { instance, args, .. }| (instance, args))
            .collect(),
        other => panic!("expected instances, got {other:?}"),
    }
}

fn check(workspace: &Workspace) -> (bool, String) {
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_lucyd"))
        .arg("--workspace")
        .arg(workspace.path())
        .arg("check")
        .output()
        .unwrap();
    let text = String::from_utf8_lossy(&output.stdout).into_owned();
    (output.status.success(), text)
}

#[tokio::test]
async fn arguments_after_the_at_sign_name_the_instance_and_reach_its_units() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    let name = started(&mut daemon, "demo.sim@so_arm101_urdf:cube", &[]).await;
    assert_eq!(name, "demo.sim@so_arm101_urdf");
    assert_eq!(
        given(&daemon, "demo.server@so_arm101_urdf").await,
        ["so_arm101_urdf", "cube", "so_arm101_urdf"]
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_bare_template_gets_its_instance_from_the_arguments_and_the_default() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    let name = started(&mut daemon, "demo.sim@", &["so_arm101_urdf"]).await;
    assert_eq!(name, "demo.sim@so_arm101_urdf");
    assert_eq!(
        given(&daemon, "demo.server@so_arm101_urdf").await[1],
        "default"
    );
    let name = started(&mut daemon, "demo.pair@", &ROBOTS).await;
    assert_eq!(name, "demo.pair@so_arm101_urdf+inmoov_urdf");
    daemon
        .send(Command::Stop { unit: name.clone() })
        .await
        .unwrap();
    daemon.wait_for(&name, ActiveState::Inactive).await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn an_instance_name_can_be_imposed_and_joined_by_a_tool() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    started(&mut daemon, "demo.sim@left", &["so_arm101_urdf", "cube"]).await;
    assert_eq!(
        given(&daemon, "demo.server@left").await,
        ["so_arm101_urdf", "cube", "left"]
    );
    // The tool declares one argument and the instance holds two.
    started(&mut daemon, "demo.tool@left", &[]).await;
    assert_eq!(
        given(&daemon, "demo.tool@left").await,
        ["so_arm101_urdf", "left"]
    );
    assert_eq!(
        instances(&daemon).await,
        [(
            "left".into(),
            vec!["so_arm101_urdf".into(), "cube".to_string()]
        )]
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_running_instance_keeps_its_arguments_and_only_takes_the_missing_ones() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    started(&mut daemon, "demo.tool@so_arm101_urdf", &[]).await;
    // `world` was not known yet: it can be completed.
    started(&mut daemon, "demo.sim@so_arm101_urdf:cube", &[]).await;
    let error = start(&daemon, "demo.sim@so_arm101_urdf:default", &[])
        .await
        .unwrap_err();
    assert!(
        error.contains("already running with argument `cube`"),
        "{error}"
    );
    // A default never competes with the recorded value.
    start(&daemon, "demo.sim@so_arm101_urdf", &[])
        .await
        .unwrap();
    assert_eq!(instances(&daemon).await[0].1, ["so_arm101_urdf", "cube"]);
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_refused_start_leaves_a_running_instance_as_it_was() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    started(&mut daemon, "demo.tool@so_arm101_urdf", &[]).await;
    let before = instances(&daemon).await;
    // The arguments are valid, the dependency is not.
    let error = start(&daemon, "demo.broken@so_arm101_urdf:cube", &[])
        .await
        .unwrap_err();
    assert!(error.contains("nowhere"), "{error}");
    assert_eq!(instances(&daemon).await, before);
    started(&mut daemon, "demo.sim@so_arm101_urdf:default", &[]).await;
    daemon.shutdown().await;
}

#[tokio::test]
async fn bad_arguments_are_refused_and_nothing_is_recorded() {
    let workspace = workspace();
    let daemon = Daemon::start(&workspace).await;
    for (unit, args, expected) in [
        (
            "demo.sim@so_arm101_urdf:nope",
            vec![],
            "known: cube, default",
        ),
        (
            "demo.sim@",
            vec!["so_arm101_urdf", "../x"],
            "not a known world",
        ),
        (
            "demo.sim@",
            vec!["so_arm101_urdf", "notes"],
            "not a known world",
        ),
        ("demo.sim@so_arm101_urdf:cube:x", vec![], "at most 2"),
        ("demo.free@a:b", vec![], "at most 1"),
        (
            "demo.sim@so_arm101_urdf:cube",
            vec!["inmoov_urdf"],
            "not both",
        ),
        ("demo.sim@", vec![], "argument `robot`"),
        ("demo.pair@so_arm101_urdf", vec![], "argument `right`"),
        ("demo.sim@nope", vec![], "not an installed module"),
        ("demo.free@", vec![], "give an instance"),
        ("demo.free@", vec!["../x"], "not an instance name"),
        ("demo.free@", vec![".."], "not a safe instance name"),
        ("demo.server@arm", vec![], "has no argument 2"),
    ] {
        let error = start(&daemon, unit, &args).await.unwrap_err();
        assert!(error.contains(expected), "{unit} {args:?}: {error}");
    }
    assert!(instances(&daemon).await.is_empty());
    let error = daemon
        .send(Command::Stop {
            unit: "demo.sim@so_arm101_urdf:cube".into(),
        })
        .await
        .unwrap_err();
    assert!(error.contains("not an instance name"), "{error}");
    daemon.shutdown().await;
}

#[tokio::test]
async fn restart_and_reload_keep_every_argument() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    started(&mut daemon, "demo.sim@left", &["so_arm101_urdf", "cube"]).await;
    started(&mut daemon, "demo.tool@left", &[]).await;
    let expected = ["so_arm101_urdf", "cube", "left"];
    for command in [
        Command::Stop {
            unit: "demo.sim@left".into(),
        },
        Command::Stop {
            unit: "demo.server@left".into(),
        },
    ] {
        daemon.send(command).await.unwrap();
    }
    daemon
        .wait_for("demo.server@left", ActiveState::Inactive)
        .await;
    daemon
        .wait_for("demo.sim@left", ActiveState::Inactive)
        .await;
    daemon.send(Command::Reload).await.unwrap();
    assert_eq!(given(&daemon, "demo.server@left").await, expected);
    daemon
        .send(Command::Restart {
            unit: "demo.sim@left".into(),
        })
        .await
        .unwrap();
    daemon.wait_for("demo.sim@left", ActiveState::Active).await;
    assert_eq!(given(&daemon, "demo.server@left").await, expected);
    daemon.shutdown().await;
}

#[cfg(unix)]
#[tokio::test]
async fn a_crash_relaunches_every_unit_with_the_arguments_of_the_instance() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    started(&mut daemon, "demo.sim@left", &["so_arm101_urdf", "cube"]).await;
    started(&mut daemon, "demo.tool@left", &[]).await;
    unsafe {
        libc::kill(daemon.pid() as i32, libc::SIGKILL);
    }
    drop(daemon);
    let _ = std::fs::remove_file(address_file(workspace.path()));
    let _ = std::fs::remove_file(ws_address_file(workspace.path()));

    let daemon = Daemon::start(&workspace).await;
    wait_active(&daemon, "demo.server@left").await;
    wait_active(&daemon, "demo.tool@left").await;
    assert_eq!(
        given(&daemon, "demo.server@left").await,
        ["so_arm101_urdf", "cube", "left"]
    );
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_unit_is_saved_before_it_is_announced() {
    let workspace = workspace();
    let mut daemon = Daemon::start(&workspace).await;
    for robot in ROBOTS {
        let unit = started(&mut daemon, "demo.tool@", &[robot]).await;
        let saved = std::fs::read_to_string(workspace.file(".lucy/run/instances.json")).unwrap();
        assert!(saved.contains(&unit), "{unit} is active but not in {saved}");
    }
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_snapshot_of_the_former_format_keeps_its_argument() {
    let workspace = workspace();
    let runtime = lucyd_proto::address::runtime_dir(workspace.path());
    std::fs::create_dir_all(&runtime).unwrap();
    std::fs::write(
        runtime.join("instances.json"),
        r#"[{"instance":"left","arg":"so_arm101_urdf","units":[{"name":"demo.tool@left"}]},
            {"instance":"inmoov_urdf","units":[{"name":"demo.tool@inmoov_urdf"}]}]"#,
    )
    .unwrap();
    let daemon = Daemon::start(&workspace).await;
    wait_active(&daemon, "demo.tool@left").await;
    wait_active(&daemon, "demo.tool@inmoov_urdf").await;
    assert_eq!(
        given(&daemon, "demo.tool@left").await,
        ["so_arm101_urdf", "left"]
    );
    assert_eq!(
        given(&daemon, "demo.tool@inmoov_urdf").await,
        ["inmoov_urdf", "inmoov_urdf"]
    );
    daemon.shutdown().await;
}

async fn wait_active(daemon: &Daemon, unit: &str) {
    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(15);
    while daemon.detail(unit).await.summary.state != ActiveState::Active {
        assert!(std::time::Instant::now() < deadline, "{unit} never active");
        tokio::time::sleep(std::time::Duration::from_millis(50)).await;
    }
}

#[tokio::test]
async fn the_listing_tells_what_each_template_takes() {
    let workspace = workspace();
    let daemon = Daemon::start(&workspace).await;
    let args = daemon.detail("demo.sim@").await.summary.args;
    assert_eq!(args[0].module_type.as_deref(), Some("robot"));
    assert_eq!(args[1].name, "world");
    assert_eq!(args[1].choices, ["cube", "default"]);
    assert_eq!(args[1].default.as_deref(), Some("default"));
    daemon.shutdown().await;
}

#[tokio::test]
async fn a_module_without_the_files_a_template_needs_is_refused() {
    let workspace = workspace();
    std::fs::write(workspace.file("robots/so_arm101_urdf/gazebo.yaml"), "").unwrap();
    let daemon = Daemon::start(&workspace).await;
    let args = daemon.detail("demo.physics@").await.summary.args;
    assert_eq!(args[0].refused, ["inmoov_urdf"]);
    let tool = daemon.detail("demo.tool@").await.summary.args;
    assert!(tool[0].refused.is_empty());
    let error = start(&daemon, "demo.physics@", &["inmoov_urdf"])
        .await
        .unwrap_err();
    assert!(error.contains("has no `gazebo.yaml`"), "{error}");
    let unit = start(&daemon, "demo.physics@", &["so_arm101_urdf"]).await;
    assert_eq!(unit.unwrap(), "demo.physics@so_arm101_urdf");
    daemon.shutdown().await;
}

#[test]
fn check_accepts_units_that_share_the_arguments_of_their_target() {
    let without_broken = units()
        .split("[units.\"broken@\"]")
        .next()
        .unwrap()
        .to_string();
    let (ok, text) = check(&workspace_with(&without_broken));
    assert!(ok, "{text}");
}

fn declaring(unit: &str, args: &str) -> String {
    format!("[units.\"x@\"]\ntype = \"target\"\n{unit}\n{args}")
}

fn arg(name: &str, rest: &str) -> String {
    format!("[[units.\"x@\".args]]\nname = \"{name}\"\n{rest}\n")
}

#[test]
fn check_reports_bad_declarations() {
    let robot = arg("robot", "kind = \"module\"\nmodule_type = \"robot\"");
    let other = arg("other", "kind = \"module\"\nmodule_type = \"robot\"");
    let world = |rest: &str| arg("world", &format!("kind = \"file\"\n{rest}"));
    let sdf = "extension = \"sdf\"\ndir = ";
    for (toml, expected) in [
        (declaring("", &(robot.clone() + &other)), "need `instance`"),
        (
            declaring("instance = \"%1+%3\"", &(robot.clone() + &other)),
            "`%3`, which is not declared",
        ),
        (declaring("instance = \"one\"", &robot), "uses no argument"),
        (declaring("instance = \"%1:a\"", &robot), "`instance`:"),
        (declaring("", &(robot.clone() + &robot)), "declared twice"),
        (
            declaring("", &arg("robot", "kind = \"module\"")),
            "needs `module_type`",
        ),
        (declaring("", &world("")), "needs `dir` and `extension`"),
        (
            declaring("", &world(&format!("{sdf}\"%w/nowhere\""))),
            "no folder",
        ),
        (
            declaring("", &world(&format!("{sdf}\"%w/%1\""))),
            "only a template",
        ),
        (
            declaring("", &world(&format!("{sdf}\"%w/worlds\"\ndefault = \"no\""))),
            "default of `world`",
        ),
        (
            "[units.x]\ntype = \"target\"\ninstance = \"%1\"\n".into(),
            "only for template units",
        ),
        (
            format!(
                "[units.\"x@\"]\ntype = \"service\"\nexec = {}\n",
                exec(&["%a"])
            ),
            "use `%1`",
        ),
    ] {
        let (ok, text) = check(&workspace_with(&toml));
        assert!(!ok && text.contains(expected), "{toml}\n=> {text}");
    }
}

#[test]
fn check_ignores_files_and_robots_of_a_module_that_is_not_installed() {
    let world = arg(
        "world",
        "kind = \"file\"\nextension = \"sdf\"\ndir = \"%w/backends/gazebo/worlds\"\ndefault = \"default\"",
    );
    let (ok, text) = check(&workspace_with(&declaring("", &world)));
    assert!(ok, "{text}");
}
