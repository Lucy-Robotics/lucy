use std::net::SocketAddr;

use lucyd_proto::{ActiveState, Command, ModuleInfo, UnitKind, UnitSummary};

use super::{App, Input, Key, Link, Panel};
use crate::rows::Row;

fn unit(name: &str, template: bool, instance_of: Option<&str>) -> UnitSummary {
    UnitSummary {
        name: name.into(),
        module: name.split('.').next().unwrap().into(),
        kind: UnitKind::Service,
        state: ActiveState::Inactive,
        template,
        instance_of: instance_of.map(Into::into),
        job: None,
        description: None,
        unavailable: None,
        tags: vec![],
        arg_module_type: None,
    }
}

fn module(id: &str, module_type: &str, units: Vec<UnitSummary>) -> ModuleInfo {
    ModuleInfo {
        id: id.into(),
        module_type: module_type.into(),
        path: id.into(),
        units,
    }
}

fn address() -> SocketAddr {
    "127.0.0.1:7420".parse().unwrap()
}

fn loaded() -> App {
    let mut app = App::default();
    app.update(Input::Connected {
        address: address(),
        version: "0.1.0".into(),
        workspace: "/ws".into(),
    });
    app.update(Input::Modules(vec![
        module(
            "core",
            "core",
            vec![
                unit("core.api", false, None),
                unit("core.rsp@", true, None),
                unit("core.rsp@so_arm101_urdf", false, Some("core.rsp@")),
            ],
        ),
        module("so_arm101_urdf", "robot", vec![]),
    ]));
    app
}

fn select(app: &mut App, name: &str) -> Vec<Command> {
    let position = app
        .rows()
        .iter()
        .position(|row| row.unit().is_some_and(|unit| unit.name == name))
        .unwrap();
    app.cursor = 0;
    let mut commands = vec![];
    for _ in 0..position {
        commands = app.update(Input::Key(Key::Down));
    }
    commands
}

#[test]
fn connecting_subscribes_then_lists_the_modules() {
    let mut app = App::default();
    let commands = app.update(Input::Connected {
        address: address(),
        version: "0.1.0".into(),
        workspace: "/ws".into(),
    });
    assert_eq!(commands, [Command::Subscribe, Command::List]);
    assert!(matches!(app.link, Link::Connected { .. }));
}

#[test]
fn losing_the_daemon_turns_the_link_back_to_connecting() {
    let mut app = loaded();
    app.update(Input::Disconnected);
    assert_eq!(
        app.link,
        Link::Connecting {
            address: Some(address())
        }
    );
}

#[test]
fn first_listing_expands_modules_that_have_units() {
    let app = loaded();
    assert!(app.expanded.contains("core"));
    assert!(!app.expanded.contains("so_arm101_urdf"));
}

#[test]
fn moving_onto_a_unit_asks_for_its_detail() {
    let mut app = loaded();
    let commands = select(&mut app, "core.api");
    assert_eq!(
        commands,
        [Command::Get {
            unit: "core.api".into()
        }]
    );
}

#[test]
fn start_on_a_plain_unit_sends_start() {
    let mut app = loaded();
    select(&mut app, "core.api");
    assert_eq!(
        app.update(Input::Key(Key::Char('s'))),
        [Command::Start {
            unit: "core.api".into(),
            arg: None
        }]
    );
}

#[test]
fn start_on_a_template_picks_a_robot_instance() {
    let mut app = loaded();
    select(&mut app, "core.rsp@");
    assert!(app.update(Input::Key(Key::Char('s'))).is_empty());
    assert_eq!(app.picker.as_ref().unwrap().choices, ["so_arm101_urdf"]);
    assert_eq!(
        app.update(Input::Key(Key::Enter)),
        [Command::Start {
            unit: "core.rsp@so_arm101_urdf".into(),
            arg: None
        }]
    );
    assert!(app.picker.is_none());
}

fn select_module(app: &mut App, id: &str) {
    app.cursor = app
        .rows()
        .iter()
        .position(|row| matches!(row, Row::Module { module, .. } if module.id == id))
        .unwrap();
}

#[test]
fn start_on_a_module_without_units_says_it_declares_none() {
    let mut app = loaded();
    select_module(&mut app, "so_arm101_urdf");
    assert!(app.update(Input::Key(Key::Char('s'))).is_empty());
    assert_eq!(
        app.notice.as_deref(),
        Some("module so_arm101_urdf declares no unit")
    );
}

#[test]
fn stop_on_a_module_with_units_asks_for_one_of_them() {
    let mut app = loaded();
    select_module(&mut app, "core");
    assert!(app.update(Input::Key(Key::Char('x'))).is_empty());
    assert_eq!(app.notice.as_deref(), Some("pick a unit of module core"));
}

#[test]
fn stop_on_a_template_is_refused_with_a_notice() {
    let mut app = loaded();
    select(&mut app, "core.rsp@");
    assert!(app.update(Input::Key(Key::Char('x'))).is_empty());
    assert!(app.notice.is_some());
}

#[test]
fn dependency_view_asks_for_the_tree() {
    let mut app = loaded();
    select(&mut app, "core.api");
    let commands = app.update(Input::Key(Key::Char('d')));
    assert_eq!(app.panel, Panel::Dependencies);
    assert!(commands.contains(&Command::Tree {
        unit: "core.api".into()
    }));
}

#[test]
fn state_event_updates_the_unit_and_refreshes_the_selection() {
    let mut app = loaded();
    select(&mut app, "core.api");
    let commands = app.update(Input::State {
        unit: "core.api".into(),
        state: ActiveState::Active,
        job: None,
    });
    assert_eq!(app.selected_unit().unwrap().state, ActiveState::Active);
    assert_eq!(
        commands,
        [Command::Get {
            unit: "core.api".into()
        }]
    );
}

#[test]
fn state_of_an_unknown_instance_reloads_the_listing() {
    let mut app = loaded();
    let commands = app.update(Input::State {
        unit: "core.rsp@inmoov_urdf".into(),
        state: ActiveState::Activating,
        job: None,
    });
    assert_eq!(commands, [Command::List]);
}

#[test]
fn collapsing_from_a_unit_moves_the_cursor_to_its_module() {
    let mut app = loaded();
    select(&mut app, "core.rsp@");
    app.update(Input::Key(Key::Left));
    assert!(!app.expanded.contains("core"));
    assert_eq!(app.cursor, 0);
}
