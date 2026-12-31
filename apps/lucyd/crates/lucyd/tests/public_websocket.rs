mod support;

use std::net::SocketAddr;

use lucyd_proto::{ActiveState, Command, Event};
use support::{exec, Daemon, Workspace, WsClient};

const WEBSITE: Option<&str> = Some("https://demo.lucy-robotics.com");

fn demo_workspace() -> Workspace {
    let workspace = Workspace::with_module("");
    let modules = r#"{"modules":[
        {"id":"lucy","module_type":"core","path":"lucy"},
        {"id":"arm","module_type":"robot","path":"arm"},
        {"id":"car","module_type":"robot","path":"car"}]}"#;
    std::fs::write(workspace.file("installer/modules.json"), modules).unwrap();
    for id in ["lucy", "arm", "car"] {
        std::fs::create_dir_all(workspace.file(id)).unwrap();
        std::fs::write(workspace.file(id).join("module.toml"), "").unwrap();
    }
    let sleep = exec(&["sleep"]);
    let units = format!(
        r#"
[tags.robot]
exclusive = true

[units."emulator@"]
type = "service"
tags = ["robot"]
exec = {sleep}

[[units."emulator@".args]]
name = "robot"
kind = "module"
module_type = "robot"

[units."add@"]
type = "service"
exec = {sleep}
"#
    );
    std::fs::write(workspace.file("lucy/module.toml"), units).unwrap();
    workspace
}

fn free_address() -> SocketAddr {
    let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    listener.local_addr().unwrap()
}

fn start(unit: &str, robot: &str) -> Command {
    Command::Start {
        unit: unit.into(),
        args: vec![robot.into()],
    }
}

async fn wait_for(ws: &mut WsClient, name: &str, wanted: ActiveState) {
    ws.wait_for_event(|event| {
        matches!(event, Event::State { unit, state, .. } if unit == name && *state == wanted)
    })
    .await;
}

#[tokio::test]
async fn a_website_visitor_switches_the_emulated_robot_and_nothing_else() {
    let workspace = demo_workspace();
    let public = free_address();
    let headless = Daemon::spawn_with(&workspace, &["--public-listen", &public.to_string()]);
    let daemon = Daemon::attach(headless, &workspace).await;
    let mut visitor = WsClient::connect_with_origin(public, WEBSITE)
        .await
        .unwrap();
    visitor.request(Command::Subscribe).await.unwrap();

    visitor
        .request(start("lucy.emulator@", "arm"))
        .await
        .unwrap();
    wait_for(&mut visitor, "lucy.emulator@arm", ActiveState::Active).await;
    let stop = Command::Stop {
        unit: "lucy.emulator@arm".into(),
    };
    visitor.request(stop).await.unwrap();
    wait_for(&mut visitor, "lucy.emulator@arm", ActiveState::Inactive).await;
    visitor
        .request(start("lucy.emulator@", "car"))
        .await
        .unwrap();
    wait_for(&mut visitor, "lucy.emulator@car", ActiveState::Active).await;

    for refused in [
        start("lucy.change@", "arm"),
        Command::Reload,
        Command::Shutdown,
    ] {
        let error = visitor.request(refused).await.unwrap_err();
        assert!(
            error.contains("is not allowed"),
            "unexpected error: {error}"
        );
    }
    let unknown = visitor.request(start("lucy.emulator@", "../arm")).await;
    assert!(unknown.is_err(), "only an installed robot can start");
    let local_only = WsClient::connect_with_origin(daemon.ws_address, WEBSITE).await;
    assert!(
        local_only.is_err(),
        "the website only reaches the public port"
    );

    daemon.shutdown().await;
}
