use lucyd_proto::{ActiveState, UnitSummary};
use ratatui::layout::{Constraint, Layout, Rect};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::Paragraph;
use ratatui::Frame;

use crate::app::App;
use crate::launch::{short_name, Entry, Target, PANEL_UNIT, PANEL_URL};

const DIM: Style = Style::new().fg(Color::DarkGray);

pub fn draw(frame: &mut Frame, area: Rect, app: &App) {
    let [list, hint] = Layout::vertical([Constraint::Min(1), Constraint::Length(1)]).areas(area);
    let entries = app.launch_entries();
    if entries.is_empty() {
        let reason = if app.modules.is_empty() {
            ""
        } else {
            app.no_launch_reason()
        };
        frame.render_widget(
            Paragraph::new(Line::styled(reason, Style::new().fg(Color::Yellow))),
            list,
        );
        return;
    }
    let mut lines: Vec<Line> = Vec::new();
    let mut selected = 0;
    let mut section: Option<&str> = None;
    for (index, entry) in entries.iter().enumerate() {
        if section != Some(entry.section.as_str()) {
            if section.is_some() {
                lines.push(Line::raw(""));
            }
            section = Some(entry.section.as_str());
            lines.push(Line::styled(
                entry.section.clone(),
                Style::new().add_modifier(Modifier::BOLD),
            ));
        }
        if index == app.launch_cursor {
            selected = lines.len();
        }
        lines.push(row(app, entry, index == app.launch_cursor));
    }
    let scroll = (selected + 1).saturating_sub(list.height as usize) as u16;
    frame.render_widget(Paragraph::new(lines).scroll((scroll, 0)), list);
    if app.has_unapplied() {
        frame.render_widget(
            Paragraph::new(Line::styled(
                "Unapplied changes: press Enter to apply",
                Style::new().fg(Color::Yellow),
            )),
            hint,
        );
    }
}

fn row<'a>(app: &App, entry: &Entry<'a>, cursor: bool) -> Line<'a> {
    let (checked, name, unit) = match entry.target {
        Target::Robot(robot) => (app.selected_robot() == Some(robot), robot.to_string(), None),
        Target::Unit(unit) => (app.is_checked(unit), unit_name(unit), Some(unit)),
    };
    let mark = match (entry.radio, checked) {
        (true, true) => "(•)",
        (true, false) => "( )",
        (false, true) => "[x]",
        (false, false) => "[ ]",
    };
    let style = if cursor {
        Style::new().add_modifier(Modifier::REVERSED)
    } else {
        Style::new()
    };
    let mut spans = vec![Span::styled(format!("  {mark} {name}"), style)];
    if let Some(unit) = unit {
        spans.extend(status(app, unit));
        if unit.name == PANEL_UNIT && app.is_on(unit) {
            spans.push(Span::styled(
                format!(" {PANEL_URL}"),
                Style::new().fg(Color::Cyan),
            ));
        }
        if let Some(description) = &unit.description {
            spans.push(Span::styled(format!("  {description}"), DIM));
        }
    }
    Line::from(spans)
}

fn unit_name(unit: &UnitSummary) -> String {
    if unit.template {
        short_name(unit).to_string()
    } else {
        unit.name.clone()
    }
}

fn status(app: &App, unit: &UnitSummary) -> Option<Span<'static>> {
    let state = app
        .launch_unit(unit)
        .and_then(|name| app.unit(&name))?
        .state;
    let (label, color) = match state {
        ActiveState::Inactive => return None,
        ActiveState::Active => (" [RUNNING]", Color::Green),
        ActiveState::Activating => (" [LOADING]", Color::Yellow),
        ActiveState::Deactivating => (" [STOPPING]", Color::Yellow),
        ActiveState::Failed => (" [FAILED]", Color::Red),
    };
    Some(Span::styled(label, Style::new().fg(color)))
}
