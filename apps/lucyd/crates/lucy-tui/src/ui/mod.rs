mod detail;
mod footer;
mod glyph;
mod launch;
mod tree;

use ratatui::layout::{Constraint, Layout, Rect};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::Line;
use ratatui::widgets::{Block, Clear, Paragraph, Tabs};
use ratatui::Frame;

use crate::app::{App, Panel, Picker, Tab};

pub fn launch_height(height: u16) -> u16 {
    height.saturating_sub(1)
}

pub fn draw(frame: &mut Frame, app: &App) {
    let [tabs, page] =
        Layout::vertical([Constraint::Length(1), Constraint::Min(1)]).areas(frame.area());
    let [main, _] = Layout::vertical([Constraint::Min(1), Constraint::Length(2)]).areas(page);
    draw_tabs(frame, tabs, app);
    let mut has_footer = true;
    match app.tab {
        Tab::Launch => has_footer = launch::draw(frame, page, app),
        Tab::Units => {
            let [left, right] =
                Layout::horizontal([Constraint::Percentage(40), Constraint::Percentage(60)])
                    .areas(main);
            tree::draw(frame, left, app);
            match app.panel {
                Panel::Detail => detail::draw_detail(frame, right, app),
                Panel::Dependencies => detail::draw_dependencies(frame, right, app),
            }
        }
    }
    if has_footer {
        footer::draw(frame, page, app);
    }
    if let Some(picker) = &app.picker {
        draw_picker(frame, main, picker);
    }
    if app.launch.confirm_exit {
        launch::draw_quit_box(frame, frame.area());
    }
}

fn draw_picker(frame: &mut Frame, area: Rect, picker: &Picker) {
    let width = picker
        .robots
        .iter()
        .map(|robot| robot.len())
        .chain([picker.template.len()])
        .max()
        .unwrap_or(0) as u16
        + 10;
    let height = picker.robots.len() as u16 + 2;
    let popup = area.centered(
        Constraint::Length(width.min(area.width)),
        Constraint::Length(height.min(area.height)),
    );
    let lines: Vec<Line> = picker
        .robots
        .iter()
        .enumerate()
        .map(|(index, robot)| {
            let style = if index == picker.cursor {
                Style::new().add_modifier(Modifier::REVERSED)
            } else {
                Style::new()
            };
            Line::styled(format!(" {robot} "), style)
        })
        .collect();
    let block = Block::bordered()
        .border_style(Style::new().fg(Color::Cyan))
        .title(format!(" {} ", picker.template));
    frame.render_widget(Clear, popup);
    frame.render_widget(Paragraph::new(lines).block(block), popup);
}

fn draw_tabs(frame: &mut Frame, area: Rect, app: &App) {
    let selected = Tab::ALL.iter().position(|tab| *tab == app.tab);
    let tabs = Tabs::new(Tab::ALL.map(Tab::title))
        .select(selected)
        .style(Style::new().fg(Color::DarkGray))
        .highlight_style(
            Style::new()
                .fg(Color::Reset)
                .add_modifier(Modifier::BOLD | Modifier::REVERSED),
        )
        .divider("│");
    frame.render_widget(tabs, area);
}

fn fit(text: &str, room: usize) -> String {
    if text.chars().count() <= room {
        return text.into();
    }
    let stripped = text.trim_end_matches('.');
    if stripped.chars().count() <= room {
        return stripped.into();
    }
    let kept: String = stripped.chars().take(room.saturating_sub(3)).collect();
    let cut = format!("{}...", kept.trim_end_matches([' ', '.']));
    cut.chars().take(room).collect()
}

#[cfg(test)]
mod tests {
    use lucyd_proto::{
        ActiveState, ArgInfo, Dependencies, InstanceInfo, ModuleInfo, UnitDetail, UnitKind,
        UnitSummary,
    };
    use ratatui::backend::TestBackend;
    use ratatui::Terminal;

    use super::*;
    use crate::app::{Input, Key};

    fn screen(app: &App) -> String {
        let mut terminal = Terminal::new(TestBackend::new(100, 20)).unwrap();
        terminal.draw(|frame| draw(frame, app)).unwrap();
        let buffer = terminal.backend().buffer().clone();
        buffer.content().iter().map(|cell| cell.symbol()).collect()
    }

    fn app() -> App {
        let target = |name: &str, template: bool| UnitSummary {
            name: name.into(),
            module: "lucy".into(),
            kind: UnitKind::Target,
            state: ActiveState::Active,
            template,
            instance_of: (!template).then(|| "lucy.emulator@".into()),
            job: None,
            description: Some("Robot on the emulator backend".into()),
            unavailable: None,
            tags: vec!["robot".into()],
            args: if template {
                vec![ArgInfo {
                    name: "robot".into(),
                    module_type: Some("robot".into()),
                    ..ArgInfo::default()
                }]
            } else {
                vec![]
            },
        };
        let mut app = App::default();
        app.update(Input::Modules(vec![
            ModuleInfo {
                id: "lucy".into(),
                name: None,
                module_type: "core".into(),
                path: "modules/lucy".into(),
                units: vec![
                    target("lucy.emulator@", true),
                    target("lucy.emulator@so_arm101_urdf", false),
                ],
            },
            ModuleInfo {
                id: "so_arm101_urdf".into(),
                name: Some("SO-ARM101".into()),
                module_type: "robot".into(),
                path: "robots/so_arm101_urdf".into(),
                units: vec![],
            },
        ]));
        app.update(Input::Instances(vec![InstanceInfo {
            instance: "so_arm101_urdf".into(),
            args: vec!["so_arm101_urdf".into()],
            ports: vec![],
        }]));
        app
    }

    #[test]
    fn launch_tab_reads_like_the_old_launcher() {
        let text = screen(&app());
        for expected in [
            "> Backend",
            "      [x] Emulator [RUNNING]",
            "  Robot",
            "      [x] SO-ARM101 [RUNNING]",
            "       ↗  Add yours",
            "  Control Interfaces",
            " Up/Down  Move   Space/Enter  Select   O  Open panel   Tab  Units   D  Detach   Q/X  Quit",
        ] {
            assert!(text.contains(expected), "{expected}: {text}");
        }
    }

    fn with_unit(name: &str) -> App {
        let mut app = app();
        let mut modules = app.modules.clone();
        modules.push(ModuleInfo {
            id: "extra".into(),
            name: None,
            module_type: "addon".into(),
            path: "extra".into(),
            units: vec![UnitSummary {
                name: name.into(),
                tags: vec!["tools".into()],
                ..modules[0].units[1].clone()
            }],
        });
        modules[1..]
            .iter_mut()
            .flat_map(|m| &mut m.units)
            .for_each(|unit| unit.instance_of = None);
        app.update(Input::Modules(modules));
        app
    }

    #[test]
    fn the_log_of_a_unit_leaves_out_the_reports_for_the_panel() {
        let mut app = with_unit("oak_camera.camera");
        app.tab = Tab::Units;
        app.detail = Some(UnitDetail {
            summary: app.modules[0].units[1].clone(),
            exec: vec![],
            cwd: None,
            pid: None,
            since_unix_ms: None,
            exit_code: None,
            reason: None,
            timer: None,
            dependencies: Dependencies::default(),
            logs: vec!["Compiling".into(), r#"progress: {"total": 1}"#.into()],
        });
        let text = screen(&app);
        assert!(
            text.contains("Compiling") && !text.contains("progress: "),
            "{text}"
        );
    }

    #[test]
    fn the_tools_section_shows_only_when_a_tool_is_installed() {
        assert!(!screen(&app()).contains("  Tools"));
        let text = screen(&with_unit("oak_camera.camera"));
        assert!(text.contains("  Tools"), "{text}");
    }

    #[test]
    fn a_running_panel_lists_localhost_then_each_network_address() {
        let mut app = with_unit("control_panel.dev");
        app.launch.panel_network_urls = vec!["http://10.0.0.5:4004".into()];
        let text = screen(&app);
        let row = "Control Panel [RUNNING] (http://localhost:4004  http://10.0.0.5:4004)";
        assert!(text.contains(row), "{text}");
    }

    #[test]
    fn an_80_column_terminal_still_shows_the_open_panel_key() {
        let mut terminal = Terminal::new(TestBackend::new(80, 30)).unwrap();
        terminal.draw(|frame| draw(frame, &app())).unwrap();
        let text = terminal.backend().to_string();
        assert!(text.contains(" O  Open panel "), "{text}");
        assert!(text.contains(" Q/X  Quit"), "{text}");
    }

    #[test]
    fn a_folded_section_sums_up_what_is_on() {
        let mut app = app();
        app.update(Input::Key(Key::Left));
        let text = screen(&app);
        assert!(text.contains("> Backend  Emulator"), "{text}");
        assert!(!text.contains("[x] Emulator"), "{text}");
    }

    #[test]
    fn a_folded_backend_leaves_the_headless_choice_out() {
        let mut app = with_unit("gazebo.window@");
        let mut modules = app.modules.clone();
        let simulation = UnitSummary {
            name: "lucy.simulation@".into(),
            ..modules[0].units[0].clone()
        };
        modules[0].units.push(simulation);
        app.update(Input::Modules(modules));
        app.launch.headless = true;
        let text = screen(&app);
        assert!(text.contains("[x] Headless"), "{text}");
        app.update(Input::Key(Key::Left));
        let text = screen(&app);
        assert!(text.contains("> Backend  Emulator"), "{text}");
        assert!(!text.contains("Headless"), "{text}");
    }

    #[test]
    fn quitting_shows_what_it_stops() {
        let mut app = app();
        app.update(Input::Key(Key::Char('q')));
        let text = screen(&app);
        assert!(text.contains("Quit Lucy?"), "{text}");
        assert!(text.contains("Stops every Lucy process"), "{text}");
        assert!(text.contains(" Esc/N  Cancel"), "{text}");
    }

    #[test]
    fn a_tiny_terminal_asks_for_more_room() {
        let mut terminal = Terminal::new(TestBackend::new(39, 20)).unwrap();
        terminal.draw(|frame| draw(frame, &app())).unwrap();
        let text = terminal.backend().to_string();
        assert!(text.contains("Please increase terminal size"), "{text}");
        assert!(text.contains("(40x8 required)"), "{text}");
    }

    #[test]
    fn units_tab_shows_the_modules_and_their_units() {
        let mut app = app();
        app.update(Input::Key(Key::Tab));
        let text = screen(&app);
        assert!(text.contains("▾ lucy"), "{text}");
        app.notice = Some("no".into());
        let text = screen(&app);
        for expected in [" s  Start ", " x  Stop ", " D  Detach ", "Warning: no"] {
            assert!(text.contains(expected), "{expected}: {text}");
        }
        assert!(text.contains("emulator@so_arm101_urdf"), "{text}");
    }
}
