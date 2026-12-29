use lucyd_proto::{
    ActiveState, ArgInfo, Command, InstanceInfo, JobKind, ModuleInfo, UnitKind, UnitSummary,
};

use super::{App, Input, Key, Panel, Tab};
use crate::catalog::{Section, PANEL_SESSION, PANEL_UNIT};
use crate::last_robot::LastRobot;
use crate::launch::{robot_arguments, Page, Row, Status};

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
        args: vec![],
    }
}

fn robot_arg() -> Vec<ArgInfo> {
    vec![ArgInfo {
        name: "robot".into(),
        module_type: Some("robot".into()),
        ..ArgInfo::default()
    }]
}

fn target(name: &str, template: bool) -> UnitSummary {
    UnitSummary {
        kind: UnitKind::Target,
        tags: vec!["robot".into()],
        args: if template { robot_arg() } else { vec![] },
        ..unit(
            name,
            template,
            (!template).then(|| &name[..=name.find('@').unwrap()]),
        )
    }
}

fn module(id: &str, module_type: &str, units: Vec<UnitSummary>) -> ModuleInfo {
    ModuleInfo {
        id: id.into(),
        name: None,
        module_type: module_type.into(),
        path: id.into(),
        units,
    }
}

fn robot(id: &str, name: &str) -> ModuleInfo {
    ModuleInfo {
        name: Some(name.into()),
        ..module(id, "robot", vec![])
    }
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
                    args: robot_arg(),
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
        robot("inmoov_urdf", "InMoov"),
        robot("so_arm101_urdf", "SO-ARM101"),
    ]
}

fn loaded() -> App {
    let mut app = App::default();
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

fn point(app: &mut App, wanted: &str) {
    app.launch.cursor = app
        .launch_rows()
        .iter()
        .position(|row| match row {
            Row::Unit(unit) => unit.name == wanted,
            Row::Robot(robot) => *robot == wanted,
            Row::Section(section) => section.title() == wanted,
            Row::Link(_) => false,
            Row::Headless => wanted == "Headless",
        })
        .unwrap();
}

fn choose(app: &mut App, wanted: &str) -> Vec<Command> {
    point(app, wanted);
    press(app, Key::Char(' '))
}

fn checked(app: &App) -> Vec<String> {
    app.launch_rows()
        .iter()
        .filter(|row| app.is_checked(row))
        .map(|row| match row {
            Row::Unit(unit) => unit.name.clone(),
            Row::Robot(robot) => robot.to_string(),
            Row::Headless => "Headless".into(),
            _ => unreachable!(),
        })
        .collect()
}

fn status(app: &mut App, wanted: &str) -> Option<Status> {
    point(app, wanted);
    let rows = app.launch_rows();
    app.row_status(&rows[app.launch.cursor])
}

fn start(unit: &str, robot: Option<&str>) -> Command {
    Command::Start {
        unit: unit.into(),
        args: robot.into_iter().map(Into::into).collect(),
    }
}

/// lucyd answers a start: the unit it runs.
fn answer(app: &mut App, asked: &str, unit: &str) -> Vec<Command> {
    let commands = app.update(Input::Started {
        asked: asked.into(),
        unit: unit.into(),
    });
    commands
        .into_iter()
        .filter(|command| matches!(command, Command::Start { .. } | Command::Stop { .. }))
        .collect()
}

fn stop(unit: &str) -> Command {
    Command::Stop { unit: unit.into() }
}

fn state(app: &mut App, unit: &str, state: ActiveState, job: Option<JobKind>) -> Vec<Command> {
    let mut commands = app.update(Input::State {
        unit: unit.into(),
        state,
        job,
    });
    if commands.contains(&Command::List) {
        commands.extend(app.update(Input::Modules(app.modules.clone())));
    }
    commands
        .into_iter()
        .filter(|command| matches!(command, Command::Start { .. } | Command::Stop { .. }))
        .collect()
}

fn message(app: &App) -> &str {
    app.launch.message.as_ref().map_or("", |m| m.text.as_str())
}

fn with_rviz(app: &mut App) {
    let mut modules = app.modules.clone();
    modules.push(module(
        "ros_gui",
        "addon",
        vec![UnitSummary {
            tags: vec!["tools".into()],
            args: robot_arg(),
            ..unit("ros_gui.rviz@", true, None)
        }],
    ));
    app.update(Input::Modules(modules));
}

fn run_tool(app: &mut App, name: &str) {
    let mut modules = app.modules.clone();
    modules.last_mut().unwrap().units.push(UnitSummary {
        state: ActiveState::Active,
        ..unit(name, false, Some("ros_gui.rviz@"))
    });
    app.update(Input::Modules(modules));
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
fn losing_lucyd_closes_the_interface() {
    let mut app = loaded();
    app.update(Input::Disconnected);
    assert!(!app.running && app.lost_lucyd);
}

#[test]
fn stopping_lucy_from_the_panel_closes_the_interface_without_an_error() {
    let mut app = loaded();
    app.update(Input::ShuttingDown);
    assert!(app.running, "it shows that Lucy stops until it has");
    app.update(Input::Disconnected);
    assert!(!app.running && !app.lost_lucyd);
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
fn launch_has_the_sections_of_the_old_launcher() {
    let app = loaded();
    let titles: Vec<&str> = app
        .launch_rows()
        .iter()
        .filter_map(|row| match row {
            Row::Section(section) => Some(section.title()),
            _ => None,
        })
        .collect();
    assert_eq!(titles, ["Backend", "Robot", "Control Interfaces"]);
    assert_eq!(app.section_items(Section::Backend).len(), 2);
}

#[test]
fn robots_are_listed_default_first_then_by_name() {
    let mut app = loaded();
    let mut modules = listing();
    modules.push(robot("a_urdf", "Zed"));
    modules.push(module("koch_urdf", "robot", vec![]));
    app.update(Input::Modules(modules));
    let robots = app.robots();
    assert_eq!(
        robots,
        ["so_arm101_urdf", "inmoov_urdf", "a_urdf", "koch_urdf"]
    );
    let labels: Vec<&str> = robots.iter().map(|robot| app.robot_label(robot)).collect();
    assert_eq!(labels, ["SO-ARM101", "InMoov", "Zed", "koch_urdf"]);
}

#[test]
fn a_backend_starts_its_lucy_target_with_the_default_robot() {
    let mut app = loaded();
    assert_eq!(
        choose(&mut app, "lucy.emulator@"),
        [start("lucy.emulator@", Some("so_arm101_urdf"))]
    );
    assert_eq!(checked(&app), ["lucy.emulator@", "so_arm101_urdf"]);
    assert_eq!(message(&app), "Applying...");
}

#[test]
fn a_robot_starts_on_the_emulator_when_nothing_runs() {
    let mut app = loaded();
    assert_eq!(
        choose(&mut app, "inmoov_urdf"),
        [start("lucy.emulator@", Some("inmoov_urdf"))]
    );
}

#[test]
fn a_target_waiting_for_its_dependencies_is_loading_then_applied() {
    let mut app = loaded();
    choose(&mut app, "lucy.emulator@");
    let name = "lucy.emulator@so_arm101_urdf";
    run(&mut app, name, ActiveState::Inactive);
    state(&mut app, name, ActiveState::Inactive, Some(JobKind::Start));
    assert_eq!(status(&mut app, "lucy.emulator@"), Some(Status::Loading));
    assert_eq!(message(&app), "Configuration Applied!");
    state(&mut app, name, ActiveState::Active, None);
    assert_eq!(status(&mut app, "lucy.emulator@"), Some(Status::Running));
    assert_eq!(status(&mut app, "so_arm101_urdf"), Some(Status::Running));
}

#[test]
fn switching_the_robot_waits_for_the_old_one_to_be_down() {
    let mut app = loaded();
    let old = "lucy.emulator@inmoov_urdf";
    run(&mut app, old, ActiveState::Active);
    let commands = choose(&mut app, "so_arm101_urdf");
    assert_eq!(commands, [stop(old)]);
    assert_eq!(checked(&app), ["lucy.emulator@", "so_arm101_urdf"]);
    assert_eq!(status(&mut app, "lucy.emulator@"), Some(Status::Stopping));
    assert!(state(&mut app, old, ActiveState::Active, Some(JobKind::Stop)).is_empty());
    assert!(state(&mut app, old, ActiveState::Inactive, Some(JobKind::Stop)).is_empty());
    assert_eq!(
        state(&mut app, old, ActiveState::Inactive, None),
        [start("lucy.emulator@", Some("so_arm101_urdf"))]
    );
}

#[test]
fn a_held_start_also_waits_for_the_units_of_the_old_robot() {
    let mut app = loaded();
    let old = "lucy.emulator@so_arm101_urdf";
    let member = "core.rsp@so_arm101_urdf";
    run(&mut app, old, ActiveState::Active);
    state(&mut app, member, ActiveState::Active, None);
    choose(&mut app, "lucy.hardware@");
    state(
        &mut app,
        member,
        ActiveState::Deactivating,
        Some(JobKind::Stop),
    );
    assert!(state(&mut app, old, ActiveState::Inactive, None).is_empty());
    assert_eq!(
        state(&mut app, member, ActiveState::Inactive, None),
        [start("lucy.hardware@", Some("so_arm101_urdf"))]
    );
}

#[test]
fn leaving_a_failed_real_robot_waits_for_what_it_left_running() {
    let mut app = loaded();
    let old = "lucy.hardware@so_arm101_urdf";
    let member = "core.rsp@so_arm101_urdf";
    run(&mut app, old, ActiveState::Failed);
    state(&mut app, member, ActiveState::Active, None);
    assert_eq!(choose(&mut app, "lucy.emulator@"), [stop(old)]);
    state(&mut app, member, ActiveState::Active, Some(JobKind::Stop));
    assert!(state(&mut app, old, ActiveState::Inactive, None).is_empty());
    assert_eq!(
        state(&mut app, member, ActiveState::Inactive, None),
        [start("lucy.emulator@", Some("so_arm101_urdf"))]
    );
}

#[test]
fn a_held_start_is_checked_against_a_fresh_listing() {
    let mut app = loaded();
    let old = "lucy.emulator@so_arm101_urdf";
    run(&mut app, old, ActiveState::Active);
    choose(&mut app, "lucy.hardware@");
    let commands = app.update(Input::State {
        unit: old.into(),
        state: ActiveState::Inactive,
        job: None,
    });
    assert!(commands.contains(&Command::List));
    let mut modules = app.modules.clone();
    modules[0].units[2].job = Some(JobKind::Stop);
    let commands = app.update(Input::Modules(modules));
    assert!(commands.is_empty(), "{commands:?}");
}

#[test]
fn another_robot_does_not_inherit_a_failed_real_backend() {
    let mut app = loaded();
    let old = "lucy.hardware@inmoov_urdf";
    run(&mut app, old, ActiveState::Failed);
    assert_eq!(choose(&mut app, "so_arm101_urdf"), [stop(old)]);
    assert_eq!(
        state(&mut app, old, ActiveState::Inactive, None),
        [start("lucy.emulator@", Some("so_arm101_urdf"))]
    );
}

#[test]
fn the_real_robot_needs_a_chosen_robot_when_several_are_installed() {
    let mut app = loaded();
    assert!(choose(&mut app, "lucy.hardware@").is_empty());
    assert_eq!(message(&app), "Select a robot first");
    let one = (app.modules.iter())
        .filter(|module| module.id != "so_arm101_urdf")
        .cloned()
        .collect();
    app.update(Input::Modules(one));
    assert_eq!(
        choose(&mut app, "lucy.hardware@"),
        [start("lucy.hardware@", Some("inmoov_urdf"))]
    );
}

#[test]
fn a_second_choice_during_a_switch_is_refused_but_the_switch_can_be_cancelled() {
    let mut app = loaded();
    let old = "lucy.emulator@inmoov_urdf";
    run(&mut app, old, ActiveState::Active);
    choose(&mut app, "lucy.hardware@");
    assert!(choose(&mut app, "so_arm101_urdf").is_empty());
    assert_eq!(message(&app), "Still stopping…");
    assert!(choose(&mut app, "lucy.hardware@").is_empty());
    assert!(checked(&app).is_empty());
    assert!(state(&mut app, old, ActiveState::Inactive, None).is_empty());
}

#[test]
fn the_real_robot_only_starts_from_its_own_row() {
    let mut app = loaded();
    let hardware = "lucy.hardware@so_arm101_urdf";
    run(&mut app, hardware, ActiveState::Active);
    assert_eq!(choose(&mut app, "lucy.hardware@"), [stop(hardware)]);
    state(&mut app, hardware, ActiveState::Inactive, None);
    assert_eq!(
        choose(&mut app, "so_arm101_urdf"),
        [start("lucy.emulator@", Some("so_arm101_urdf"))]
    );
}

#[test]
fn a_robot_without_a_simulated_backend_asks_for_the_hardware_row() {
    let mut app = loaded();
    let mut modules = app.modules.clone();
    modules[1]
        .units
        .retain(|unit| unit.name != "lucy.emulator@");
    app.update(Input::Modules(modules));
    assert!(choose(&mut app, "so_arm101_urdf").is_empty());
    assert_eq!(message(&app), "Select Hardware to start the real robot");
}

#[test]
fn an_uncalibrated_real_robot_shows_calibration() {
    let mut app = loaded();
    run(
        &mut app,
        "lucy.hardware@so_arm101_urdf",
        ActiveState::Active,
    );
    let mut modules = app.modules.clone();
    modules.push(module(
        "hardware",
        "backend",
        vec![UnitSummary {
            state: ActiveState::Failed,
            ..unit("hardware.calibrated@so_arm101_urdf", false, None)
        }],
    ));
    app.update(Input::Modules(modules));
    assert_eq!(
        status(&mut app, "lucy.hardware@"),
        Some(Status::Calibration)
    );
}

#[test]
fn a_tool_starts_the_robot_it_needs() {
    let mut app = loaded();
    with_rviz(&mut app);
    let robot = "lucy.emulator@so_arm101_urdf";
    let tool = start("ros_gui.rviz@so_arm101_urdf", Some("so_arm101_urdf"));
    assert_eq!(
        choose(&mut app, "ros_gui.rviz@"),
        [start("lucy.emulator@", Some("so_arm101_urdf"))]
    );
    assert_eq!(
        checked(&app),
        ["lucy.emulator@", "so_arm101_urdf", "ros_gui.rviz@"]
    );
    assert_eq!(answer(&mut app, robot, robot), [tool]);
}

#[test]
fn headless_closes_the_gazebo_window_and_opens_it_again() {
    let mut app = loaded();
    let has_row = |app: &App| app.launch_rows().contains(&Row::Headless);
    assert!(!has_row(&app), "Gazebo is not installed");
    let mut modules = listing();
    let lucy = modules.iter_mut().find(|m| m.id == "lucy").unwrap();
    lucy.units[2].unavailable = None;
    modules.push(module(
        "gazebo",
        "backend",
        vec![unit("gazebo.window@", true, None)],
    ));
    app.update(Input::Modules(modules.clone()));
    assert!(choose(&mut app, "Headless").is_empty());
    assert_eq!(checked(&app), ["Headless"]);
    assert!(choose(&mut app, "Headless").is_empty());

    run(
        &mut app,
        "lucy.simulation@so_arm101_urdf",
        ActiveState::Active,
    );
    let window = "gazebo.window@so_arm101_urdf";
    let mut modules = app.modules.clone();
    modules.last_mut().unwrap().units.push(UnitSummary {
        state: ActiveState::Active,
        ..unit(window, false, Some("gazebo.window@"))
    });
    app.update(Input::Modules(modules));
    assert_eq!(choose(&mut app, "Headless"), [stop(window)]);
    assert_eq!(choose(&mut app, "Headless"), [start(window, None)]);
}

#[test]
fn a_start_is_followed_under_the_name_lucyd_gives() {
    let mut app = loaded();
    with_rviz(&mut app);
    choose(&mut app, "ros_gui.rviz@");
    let (asked, name) = ("lucy.emulator@so_arm101_urdf", "lucy.emulator@so+cube");
    assert_eq!(
        answer(&mut app, asked, name),
        [start("ros_gui.rviz@so+cube", Some("so_arm101_urdf"))]
    );
    app.update(Input::Instances(vec![InstanceInfo {
        instance: "so+cube".into(),
        args: vec!["so_arm101_urdf".into(), "cube".into()],
        ports: vec![],
    }]));
    run(&mut app, name, ActiveState::Active);
    run_tool(&mut app, "ros_gui.rviz@so+cube");
    assert_eq!(message(&app), "Configuration Applied!");
    assert_eq!(
        checked(&app),
        ["lucy.emulator@", "so_arm101_urdf", "ros_gui.rviz@"]
    );
}

#[test]
fn a_tool_joins_the_running_instance_whatever_its_name() {
    let mut app = loaded();
    with_rviz(&mut app);
    app.update(Input::Instances(vec![InstanceInfo {
        instance: "left".into(),
        args: vec!["inmoov_urdf".into()],
        ports: vec![],
    }]));
    run(&mut app, "lucy.emulator@left", ActiveState::Active);
    assert_eq!(
        choose(&mut app, "ros_gui.rviz@"),
        [start("ros_gui.rviz@left", Some("inmoov_urdf"))]
    );
}

#[test]
fn a_tool_waiting_for_its_robot_can_be_unticked() {
    let mut app = loaded();
    with_rviz(&mut app);
    choose(&mut app, "ros_gui.rviz@");
    assert!(choose(&mut app, "ros_gui.rviz@").is_empty());
    let robot = "lucy.emulator@so_arm101_urdf";
    assert!(answer(&mut app, robot, robot).is_empty());
}

#[test]
fn the_other_arguments_keep_their_default() {
    let world = ArgInfo {
        name: "world".into(),
        default: Some("default".into()),
        ..ArgInfo::default()
    };
    let with = |args: Vec<ArgInfo>| UnitSummary {
        args,
        ..target("lucy.simulation@", true)
    };
    let robot_first = with([robot_arg(), vec![world.clone()]].concat());
    assert_eq!(robot_arguments(&robot_first, "arm"), ["arm"]);
    let world_first = with([vec![world], robot_arg()].concat());
    assert_eq!(robot_arguments(&world_first, "arm"), ["default", "arm"]);
}

#[test]
fn tools_stop_with_their_robot_and_follow_a_switch() {
    let mut app = loaded();
    with_rviz(&mut app);
    let (robot, tool) = ("lucy.emulator@inmoov_urdf", "ros_gui.rviz@inmoov_urdf");
    run(&mut app, robot, ActiveState::Active);
    run_tool(&mut app, tool);
    assert_eq!(
        choose(&mut app, "so_arm101_urdf"),
        [stop(robot), stop(tool)]
    );
    state(&mut app, tool, ActiveState::Inactive, None);
    assert_eq!(
        state(&mut app, robot, ActiveState::Inactive, None),
        [start("lucy.emulator@", Some("so_arm101_urdf"))]
    );
    let new = "lucy.emulator@so_arm101_urdf";
    assert_eq!(
        answer(&mut app, new, new),
        [start("ros_gui.rviz@so_arm101_urdf", Some("so_arm101_urdf"))]
    );

    let mut app = loaded();
    with_rviz(&mut app);
    run(&mut app, robot, ActiveState::Active);
    run_tool(&mut app, tool);
    assert_eq!(choose(&mut app, "inmoov_urdf"), [stop(robot), stop(tool)]);
}

fn with_session(app: &mut App) {
    let mut modules = app.modules.clone();
    modules[2].units.push(unit(PANEL_SESSION, false, None));
    app.update(Input::Modules(modules));
}

#[test]
fn the_panel_is_held_by_its_session_and_stops_with_it() {
    let mut app = loaded();
    with_session(&mut app);
    assert_eq!(choose(&mut app, PANEL_UNIT), [start(PANEL_SESSION, None)]);
    assert_eq!(checked(&app), [PANEL_UNIT]);
    state(&mut app, PANEL_SESSION, ActiveState::Active, None);
    state(&mut app, PANEL_UNIT, ActiveState::Active, None);
    assert_eq!(
        choose(&mut app, PANEL_UNIT),
        [stop(PANEL_UNIT), stop(PANEL_SESSION)]
    );
}

#[test]
fn stopping_a_robot_keeps_the_panel_it_brought_up() {
    let mut app = loaded();
    with_session(&mut app);
    let robot = "lucy.emulator@inmoov_urdf";
    run(&mut app, robot, ActiveState::Active);
    state(&mut app, PANEL_UNIT, ActiveState::Active, None);
    assert_eq!(
        choose(&mut app, "inmoov_urdf"),
        [start(PANEL_SESSION, None), stop(robot)]
    );
}

#[test]
fn a_refused_start_is_unticked_with_its_reason() {
    let mut app = loaded();
    choose(&mut app, "lucy.emulator@");
    app.update(Input::Failed("no".into()));
    assert!(checked(&app).is_empty());
    assert_eq!(message(&app), "Apply failed: no");
}

#[test]
fn the_cursor_wraps_and_sections_fold() {
    let mut app = loaded();
    press(&mut app, Key::Up);
    assert_eq!(app.launch.cursor, app.launch_rows().len() - 1);
    press(&mut app, Key::Down);
    assert_eq!(app.launch.cursor, 0);
    let open = app.launch_rows().len();
    press(&mut app, Key::Left);
    assert_eq!(app.launch_rows().len(), open - 2);
    press(&mut app, Key::Enter);
    assert_eq!(app.launch_rows().len(), open);
}

#[test]
fn a_short_terminal_folds_the_last_sections_and_refuses_to_open_them() {
    let mut app = loaded();
    app.fit(app.min_height() as u16);
    assert_eq!(app.launch_rows().len(), Section::ALL.len() - 1);
    press(&mut app, Key::Right);
    assert_eq!(message(&app), "Terminal too small to open Backend");
}

#[test]
fn quitting_asks_first_then_leaves_once_lucyd_is_gone() {
    let mut app = loaded();
    press(&mut app, Key::Char('x'));
    assert!(app.launch.confirm_exit);
    press(&mut app, Key::Char(' '));
    assert!(app.launch.confirm_exit);
    press(&mut app, Key::Escape);
    assert!(!app.launch.confirm_exit && app.running);
    press(&mut app, Key::Char('q'));
    assert_eq!(press(&mut app, Key::Char('q')), [Command::Shutdown]);
    assert!(app.running);
    app.update(Input::Disconnected);
    assert!(!app.running && !app.lost_lucyd);
}

fn after(backend: &str, robot: &str) -> App {
    let mut app = App::default();
    app.launch.last = Some(LastRobot {
        backend: backend.into(),
        robot: robot.into(),
    });
    app
}

#[test]
fn the_last_robot_starts_once_with_lucy_tui() {
    let mut app = after("lucy.emulator@", "inmoov_urdf");
    let expected = start("lucy.emulator@", Some("inmoov_urdf"));
    assert!(app.update(Input::Modules(listing())).contains(&expected));
    app.launch.forget_requests();
    assert!(!app.update(Input::Modules(listing())).contains(&expected));
}

#[test]
fn nothing_starts_by_itself_the_first_time_or_next_to_a_running_robot() {
    assert!(checked(&loaded()).is_empty());
    let mut app = after("lucy.emulator@", "inmoov_urdf");
    let mut modules = listing();
    modules[1].units.push(UnitSummary {
        state: ActiveState::Active,
        ..target("lucy.hardware@so_arm101_urdf", false)
    });
    assert!(app.update(Input::Modules(modules)).is_empty());
}

#[test]
fn the_real_robot_never_starts_by_itself() {
    let mut app = after("lucy.hardware@", "so_arm101_urdf");
    assert!(app.update(Input::Modules(listing())).is_empty());
    assert_eq!(message(&app), "Select Hardware to start SO-ARM101 again");
    assert_eq!(
        choose(&mut app, "lucy.hardware@"),
        [start("lucy.hardware@", Some("so_arm101_urdf"))]
    );
}

#[test]
fn a_last_robot_that_was_removed_is_reported() {
    let mut app = after("lucy.simulation@", "inmoov_urdf");
    assert!(app.update(Input::Modules(listing())).is_empty());
    assert_eq!(message(&app), "Gazebo is no longer installed");
    let mut app = after("lucy.emulator@", "robocar_urdf");
    assert!(app.update(Input::Modules(listing())).is_empty());
    assert_eq!(message(&app), "robocar_urdf is no longer installed");
}

#[test]
fn the_running_robot_is_remembered_after_it_stops() {
    let mut app = loaded();
    let name = "lucy.emulator@inmoov_urdf";
    run(&mut app, name, ActiveState::Active);
    state(&mut app, name, ActiveState::Inactive, None);
    assert!(app.launch.last_changed);
    assert_eq!(
        app.launch.last,
        Some(LastRobot {
            backend: "lucy.emulator@".into(),
            robot: "inmoov_urdf".into(),
        })
    );
}

#[test]
fn the_panel_opens_once_it_runs_then_on_o() {
    let mut app = loaded();
    app.launch.open_panel_at_launch = true;
    press(&mut app, Key::Char('o'));
    assert_eq!(app.launch.open.take(), None);
    assert_eq!(message(&app), "Control Panel is not running");
    state(&mut app, PANEL_UNIT, ActiveState::Active, None);
    assert_eq!(app.launch.open.take(), Some(Page::Panel));
    state(&mut app, PANEL_UNIT, ActiveState::Active, None);
    assert_eq!(app.launch.open.take(), None);
    press(&mut app, Key::Char('o'));
    assert_eq!(app.launch.open.take(), Some(Page::Panel));
}

#[test]
fn d_detaches_without_stopping_anything() {
    for key in ['d', 'D'] {
        let mut app = loaded();
        assert!(press(&mut app, Key::Char(key)).is_empty());
        assert!(!app.running);
    }
    let mut app = units_tab();
    press(&mut app, Key::Char('d'));
    assert!(app.running);
    assert!(press(&mut app, Key::Char('D')).is_empty());
    assert!(!app.running);
}

#[test]
fn ctrl_c_leaves_without_stopping_anything() {
    let mut app = loaded();
    assert!(press(&mut app, Key::Detach).is_empty());
    assert!(!app.running);
}

#[test]
fn instances_reply_is_kept_for_the_launch_tab() {
    let mut app = loaded();
    let instances = vec![InstanceInfo {
        instance: "inmoov_urdf".into(),
        args: vec!["inmoov_urdf".into()],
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
            _ => None,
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
            args: vec![]
        }]
    );
}

#[test]
fn start_on_a_template_asks_which_robot_independently_of_the_launch_tab() {
    let mut app = units_tab();
    select(&mut app, "core.rsp@");
    assert!(press(&mut app, Key::Char('s')).is_empty());
    assert!(app.picker.is_some());
    press(&mut app, Key::Down);
    assert_eq!(
        press(&mut app, Key::Enter),
        [Command::Start {
            unit: "core.rsp@".into(),
            args: vec!["so_arm101_urdf".into()],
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
