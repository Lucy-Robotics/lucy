use std::net::SocketAddr;

use lucyd_proto::{ActiveState, Command, InstanceInfo, ModuleInfo, UnitKind, UnitSummary};

use super::{App, Input, Key, Link, Panel, Tab};
use crate::launch::Target;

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

fn target(name: &str, template: bool) -> UnitSummary {
    UnitSummary {
        kind: UnitKind::Target,
        tags: vec!["robot".into()],
        arg_module_type: template.then(|| "robot".into()),
        ..unit(
            name,
            template,
            (!template).then(|| name.split('@').next().unwrap()),
        )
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

fn listing() -> Vec<ModuleInfo> {
    let mut simulation = target("lucy.simulation@", true);
    simulation.unavailable = Some("needs module `gazebo`, which is not installed".into());
    vec![
        module(
            "core",
            "core",
            vec![
                unit("core.api", false, None),
                UnitSummary {
                    arg_module_type: Some("robot".into()),
                    ..unit("core.rsp@", true, None)
                },
                unit("core.rsp@so_arm101_urdf", false, Some("core.rsp@")),
            ],
        ),
        module(
            "lucy",
            "core",
            vec![
                target("lucy.emulator@", true),
                target("lucy.hardware@", true),
                simulation,
            ],
        ),
        module(
            "control_panel",
            "core",
            vec![UnitSummary {
                tags: vec!["tools".into()],
                ..unit("control_panel.dev", false, None)
            }],
        ),
        module("inmoov_urdf", "robot", vec![]),
        module("so_arm101_urdf", "robot", vec![]),
    ]
}

fn loaded() -> App {
    let mut app = App::default();
    app.update(Input::Connected {
        address: address(),
        version: "0.1.0".into(),
        workspace: "/ws".into(),
    });
    app.update(Input::Modules(listing()));
    app
}

fn press(app: &mut App, key: Key) -> Vec<Command> {
    app.update(Input::Key(key))
}

fn units_tab() -> App {
    let mut app = loaded();
    press(&mut app, Key::Tab);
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
        commands = press(app, Key::Down);
    }
    commands
}

fn pick(app: &mut App, name: &str) {
    app.launch_cursor = app
        .launch_entries()
        .iter()
        .position(|entry| matches!(entry.target, Target::Unit(unit) if unit.name == name))
        .unwrap();
}

fn names<'a>(units: &[&'a UnitSummary]) -> Vec<&'a str> {
    units.iter().map(|unit| unit.name.as_str()).collect()
}

fn run(app: &mut App, unit: &str, state: ActiveState) {
    let mut modules = app.modules.clone();
    let lucy = modules
        .iter_mut()
        .find(|module| module.id == "lucy")
        .unwrap();
    lucy.units.push(UnitSummary {
        state,
        ..target(unit, false)
    });
    app.update(Input::Modules(modules));
}

#[test]
fn connecting_subscribes_then_lists_the_units_and_the_instances() {
    let mut app = App::default();
    let commands = app.update(Input::Connected {
        address: address(),
        version: "0.1.0".into(),
        workspace: "/ws".into(),
    });
    assert_eq!(
        commands,
        [Command::Subscribe, Command::List, Command::Instances]
    );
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
fn tab_switches_between_launch_and_units() {
    let mut app = loaded();
    assert_eq!(app.tab, Tab::Launch);
    press(&mut app, Key::Tab);
    assert_eq!(app.tab, Tab::Units);
    press(&mut app, Key::BackTab);
    assert_eq!(app.tab, Tab::Launch);
}

#[test]
fn launch_has_a_section_per_tag_and_the_robots_the_templates_take() {
    let app = loaded();
    let sections = app.sections();
    let tags: Vec<(&str, bool)> = sections.iter().map(|s| (s.tag, s.takes_robot)).collect();
    assert_eq!(tags, [("robot", true), ("tools", false)]);
    assert_eq!(
        names(&sections[0].units),
        ["lucy.emulator@", "lucy.hardware@"]
    );
    assert_eq!(names(&sections[1].units), ["control_panel.dev"]);
    assert_eq!(app.robots(), ["inmoov_urdf", "so_arm101_urdf"]);
}

#[test]
fn sections_that_take_the_robot_come_before_the_others_whatever_their_tag() {
    let mut app = loaded();
    let mut modules = listing();
    modules[2].units[0].tags = vec!["admin".into()];
    app.update(Input::Modules(modules));
    let tags: Vec<&str> = app.sections().iter().map(|s| s.tag).collect();
    assert_eq!(tags, ["robot", "admin"]);
    assert_eq!(app.launch_items().last().unwrap().name, "control_panel.dev");
}

#[test]
fn launch_lists_the_robots_then_the_units_of_each_tag() {
    let app = loaded();
    let rows: Vec<(String, bool)> = app
        .launch_entries()
        .iter()
        .map(|entry| (entry.section.clone(), entry.radio))
        .collect();
    assert_eq!(
        rows,
        [
            ("Pick a robot".to_string(), true),
            ("Pick a robot".to_string(), true),
            ("robot".to_string(), true),
            ("robot".to_string(), true),
            ("tools".to_string(), false),
        ]
    );
}

#[test]
fn launch_starts_a_template_in_the_robot_instance_with_the_robot_as_argument() {
    let mut app = loaded();
    press(&mut app, Key::Down);
    press(&mut app, Key::Char(' '));
    pick(&mut app, "lucy.emulator@");
    press(&mut app, Key::Char(' '));
    assert!(app.has_unapplied());
    assert_eq!(
        press(&mut app, Key::Enter),
        [Command::Start {
            unit: "lucy.emulator@so_arm101_urdf".into(),
            arg: Some("so_arm101_urdf".into()),
        }]
    );
    assert!(!app.has_unapplied());
}

#[test]
fn launch_starts_a_plain_unit_as_it_is() {
    let mut app = loaded();
    pick(&mut app, "control_panel.dev");
    press(&mut app, Key::Char(' '));
    assert_eq!(
        press(&mut app, Key::Enter),
        [Command::Start {
            unit: "control_panel.dev".into(),
            arg: None,
        }]
    );
}

#[test]
fn launch_applies_nothing_until_something_is_toggled() {
    let mut app = loaded();
    assert!(press(&mut app, Key::Enter).is_empty());
    pick(&mut app, "control_panel.dev");
    press(&mut app, Key::Char(' '));
    press(&mut app, Key::Char(' '));
    assert!(!app.has_unapplied());
    assert!(press(&mut app, Key::Enter).is_empty());
}

#[test]
fn launch_unchecking_a_running_unit_stops_it() {
    let mut app = loaded();
    run(&mut app, "lucy.emulator@inmoov_urdf", ActiveState::Active);
    pick(&mut app, "lucy.emulator@");
    press(&mut app, Key::Char(' '));
    assert_eq!(
        press(&mut app, Key::Enter),
        [Command::Stop {
            unit: "lucy.emulator@inmoov_urdf".into()
        }]
    );
}

#[test]
fn launch_swaps_the_backend_once_the_old_one_is_down() {
    let mut app = loaded();
    run(&mut app, "lucy.emulator@inmoov_urdf", ActiveState::Active);
    pick(&mut app, "lucy.hardware@");
    press(&mut app, Key::Char(' '));
    assert_eq!(
        press(&mut app, Key::Enter),
        [Command::Stop {
            unit: "lucy.emulator@inmoov_urdf".into()
        }]
    );
    let stopping = Input::State {
        unit: "lucy.emulator@inmoov_urdf".into(),
        state: ActiveState::Deactivating,
        job: None,
    };
    assert!(!app.update(stopping).contains(&Command::Start {
        unit: "lucy.hardware@inmoov_urdf".into(),
        arg: Some("inmoov_urdf".into()),
    }));
    let down = app.update(Input::State {
        unit: "lucy.emulator@inmoov_urdf".into(),
        state: ActiveState::Inactive,
        job: None,
    });
    assert!(down.contains(&Command::Start {
        unit: "lucy.hardware@inmoov_urdf".into(),
        arg: Some("inmoov_urdf".into()),
    }));
    assert!(app.waiting.is_none());
}

#[test]
fn launch_without_tagged_units_says_how_to_tag_one() {
    let mut app = loaded();
    let untagged = listing()
        .into_iter()
        .filter(|m| m.id != "lucy" && m.id != "control_panel")
        .collect();
    app.update(Input::Modules(untagged));
    assert!(app.launch_entries().is_empty());
    assert!(press(&mut app, Key::Enter).is_empty());
    assert_eq!(
        app.no_launch_reason(),
        "no unit is tagged: add `tags = [...]` to a unit in its module.toml"
    );
}

#[test]
fn instances_reply_is_kept_for_the_launch_tab() {
    let mut app = loaded();
    let instances = vec![InstanceInfo {
        instance: "inmoov_urdf".into(),
        arg: Some("inmoov_urdf".into()),
        ports: vec![],
    }];
    app.update(Input::Instances(instances.clone()));
    assert_eq!(app.instances, instances);
}

#[test]
fn moving_onto_a_unit_asks_for_its_detail() {
    let mut app = units_tab();
    let commands = select(&mut app, "core.api");
    assert_eq!(
        commands,
        [Command::Get {
            unit: "core.api".into()
        }]
    );
}

#[test]
fn units_tab_shows_the_modules_with_units_expanded() {
    let app = units_tab();
    let modules: Vec<&str> = app
        .rows()
        .iter()
        .filter_map(|row| match row {
            crate::rows::Row::Module { module, .. } => Some(module.id.as_str()),
            crate::rows::Row::Unit { .. } => None,
        })
        .collect();
    assert_eq!(modules, ["core", "lucy", "control_panel"]);
    assert_eq!(app.rows().len(), 3 + 3 + 2 + 1);
}

#[test]
fn units_tab_hides_unavailable_templates() {
    let app = units_tab();
    assert!(app
        .rows()
        .iter()
        .filter_map(|row| row.unit())
        .all(|unit| unit.name != "lucy.simulation@"));
}

#[test]
fn start_on_a_plain_unit_sends_start() {
    let mut app = units_tab();
    select(&mut app, "core.api");
    assert_eq!(
        press(&mut app, Key::Char('s')),
        [Command::Start {
            unit: "core.api".into(),
            arg: None
        }]
    );
}

#[test]
fn start_on_a_template_asks_which_robot_independently_of_the_launch_tab() {
    let mut app = units_tab();
    app.robot_cursor = 0;
    select(&mut app, "core.rsp@");
    assert!(press(&mut app, Key::Char('s')).is_empty());
    assert!(app.picker.is_some());
    press(&mut app, Key::Down);
    assert_eq!(
        press(&mut app, Key::Enter),
        [Command::Start {
            unit: "core.rsp@so_arm101_urdf".into(),
            arg: Some("so_arm101_urdf".into()),
        }]
    );
    assert!(app.picker.is_none());
}

#[test]
fn escape_closes_the_robot_picker_without_starting() {
    let mut app = units_tab();
    select(&mut app, "core.rsp@");
    press(&mut app, Key::Char('s'));
    assert!(press(&mut app, Key::Escape).is_empty());
    assert!(app.picker.is_none());
}

#[test]
fn stop_on_a_module_asks_for_one_of_its_units() {
    let mut app = units_tab();
    app.cursor = 0;
    assert!(press(&mut app, Key::Char('x')).is_empty());
    assert_eq!(app.notice.as_deref(), Some("pick a unit of module core"));
}

#[test]
fn stop_on_a_template_is_refused_with_a_notice() {
    let mut app = units_tab();
    select(&mut app, "core.rsp@");
    assert!(press(&mut app, Key::Char('x')).is_empty());
    assert!(app.notice.is_some());
}

#[test]
fn dependency_view_asks_for_the_tree() {
    let mut app = units_tab();
    select(&mut app, "core.api");
    let commands = press(&mut app, Key::Char('d'));
    assert_eq!(app.panel, Panel::Dependencies);
    assert!(commands.contains(&Command::Tree {
        unit: "core.api".into()
    }));
}

#[test]
fn state_event_updates_the_unit_and_refreshes_the_selection() {
    let mut app = units_tab();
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
fn state_of_a_target_refreshes_the_instances() {
    let mut app = loaded();
    run(
        &mut app,
        "lucy.emulator@inmoov_urdf",
        ActiveState::Activating,
    );
    let commands = app.update(Input::State {
        unit: "lucy.emulator@inmoov_urdf".into(),
        state: ActiveState::Active,
        job: None,
    });
    assert_eq!(commands, [Command::Instances]);
}

#[test]
fn state_of_an_unknown_instance_reloads_the_listing() {
    let mut app = loaded();
    let commands = app.update(Input::State {
        unit: "core.rsp@inmoov_urdf".into(),
        state: ActiveState::Activating,
        job: None,
    });
    assert_eq!(commands, [Command::List, Command::Instances]);
}

#[test]
fn collapsing_from_a_unit_moves_the_cursor_to_its_module() {
    let mut app = units_tab();
    select(&mut app, "core.rsp@");
    press(&mut app, Key::Left);
    assert!(!app.expanded.contains("core"));
    assert!(matches!(
        app.rows()[app.cursor],
        crate::rows::Row::Module { module, .. } if module.id == "core"
    ));
}
