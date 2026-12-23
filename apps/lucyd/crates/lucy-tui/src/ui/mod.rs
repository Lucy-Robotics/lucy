mod detail;
mod glyph;
mod launch;
mod status;
mod tree;

use ratatui::layout::{Constraint, Layout, Rect};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::Line;
use ratatui::widgets::{Block, Clear, Paragraph, Tabs};
use ratatui::Frame;

use crate::app::{App, Panel, Picker, Tab};

pub fn draw(frame: &mut Frame, app: &App) {
    let [tabs, main, bar] = Layout::vertical([
        Constraint::Length(1),
        Constraint::Min(1),
        Constraint::Length(1),
    ])
    .areas(frame.area());
    draw_tabs(frame, tabs, app);
    match app.tab {
        Tab::Launch => launch::draw(frame, main, app),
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
    status::draw(frame, bar, app);
    if let Some(picker) = &app.picker {
        draw_picker(frame, main, picker);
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

#[cfg(test)]
mod tests {
    use lucyd_proto::{ActiveState, InstanceInfo, ModuleInfo, UnitKind, UnitSummary};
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
            arg_module_type: template.then(|| "robot".into()),
        };
        let mut app = App::default();
        app.update(Input::Modules(vec![
            ModuleInfo {
                id: "lucy".into(),
                module_type: "core".into(),
                path: "modules/lucy".into(),
                units: vec![
                    target("lucy.emulator@", true),
                    target("lucy.emulator@so_arm101_urdf", false),
                ],
            },
            ModuleInfo {
                id: "so_arm101_urdf".into(),
                module_type: "robot".into(),
                path: "robots/so_arm101_urdf".into(),
                units: vec![],
            },
        ]));
        app.update(Input::Instances(vec![InstanceInfo {
            instance: "so_arm101_urdf".into(),
            arg: Some("so_arm101_urdf".into()),
            ports: vec![],
        }]));
        app
    }

    #[test]
    fn launch_tab_is_one_list_of_choices_with_the_state_of_each() {
        let text = screen(&app());
        assert!(text.contains("Launch"), "{text}");
        assert!(text.contains("Pick a robot"), "{text}");
        assert!(text.contains("(•) so_arm101_urdf"), "{text}");
        assert!(text.contains("(•) emulator [RUNNING]"), "{text}");
    }

    #[test]
    fn launch_tab_flags_changes_that_are_not_applied_yet() {
        let mut app = app();
        assert!(!screen(&app).contains("Unapplied"));
        app.update(Input::Key(Key::Down));
        app.update(Input::Key(Key::Down));
        app.update(Input::Key(Key::Char(' ')));
        let text = screen(&app);
        assert!(text.contains("( ) emulator"), "{text}");
        assert!(text.contains("Unapplied changes"), "{text}");
    }

    #[test]
    fn units_tab_shows_the_modules_and_their_units() {
        let mut app = app();
        app.update(Input::Key(Key::Tab));
        let text = screen(&app);
        assert!(text.contains("▾ lucy"), "{text}");
        assert!(text.contains("emulator@so_arm101_urdf"), "{text}");
    }
}
