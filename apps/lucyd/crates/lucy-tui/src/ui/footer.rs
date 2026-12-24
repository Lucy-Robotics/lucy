use ratatui::layout::Rect;
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::Frame;

use super::fit;
use crate::app::{App, Tab};

pub type Keys = &'static [(&'static str, &'static str)];

const LAUNCH: &[Keys] = &[
    &[
        ("Up/Down", "Move"),
        ("Space/Enter", "Select"),
        ("O", "Open panel"),
        ("Tab", "Units"),
        ("D", "Detach"),
        ("Q/X", "Quit"),
    ],
    &[
        ("Space/Enter", "Select"),
        ("O", "Open panel"),
        ("Tab", "Units"),
        ("D", "Detach"),
        ("Q/X", "Quit"),
    ],
    &[("Space/Enter", "Select"), ("D", "Detach"), ("Q/X", "Quit")],
    &[("Space/Enter", "Select"), ("Q/X", "Quit")],
];
const UNITS: &[Keys] = &[
    &[
        ("s", "Start"),
        ("x", "Stop"),
        ("r", "Restart"),
        ("d", "Deps"),
        ("R", "Reload"),
        ("Tab", "Launch"),
        ("D", "Detach"),
        ("q", "Quit"),
    ],
    &[
        ("s", "Start"),
        ("x", "Stop"),
        ("r", "Restart"),
        ("Tab", "Launch"),
        ("D", "Detach"),
        ("q", "Quit"),
    ],
    &[("s", "Start"), ("x", "Stop"), ("q", "Quit")],
];
const STOPPING: &str = "Stopping all processes and exiting workspace...";

pub fn draw(frame: &mut Frame, area: Rect, app: &App) {
    let row = |from_bottom: u16| {
        let line = Rect {
            x: area.x + 2,
            y: area.bottom().saturating_sub(from_bottom),
            width: area.width.saturating_sub(2),
            height: 1,
        };
        line.intersection(area)
    };
    let room = row(1).width as usize;
    if let Some(line) = message(app, room.saturating_sub(1)) {
        frame.render_widget(line, row(2));
    }
    let choices = match app.tab {
        Tab::Launch => LAUNCH,
        Tab::Units => UNITS,
    };
    let fits = |keys: &&Keys| keys_line(keys).width() < room;
    let keys = choices.iter().find(fits).or(choices.last());
    if let Some(keys) = keys {
        frame.render_widget(keys_line(keys), row(1));
    }
}

pub fn keys_line(keys: Keys) -> Line<'static> {
    let pill = Style::new()
        .fg(Color::Cyan)
        .add_modifier(Modifier::REVERSED | Modifier::BOLD);
    let mut spans = vec![];
    for (index, (key, label)) in keys.iter().enumerate() {
        let gap = if index + 1 < keys.len() { "  " } else { "" };
        spans.push(Span::styled(format!(" {key} "), pill));
        spans.push(Span::raw(format!(" {label}{gap}")));
    }
    Line::from(spans)
}

fn message(app: &App, room: usize) -> Option<Line<'static>> {
    let bold = Style::new().add_modifier(Modifier::BOLD);
    let red = Style::new().fg(Color::Red);
    if app.quitting {
        return Some(Line::styled(fit(STOPPING, room), bold));
    }
    if let (Tab::Units, Some(notice)) = (app.tab, &app.notice) {
        return Some(Line::styled(fit(&format!("Warning: {notice}"), room), red));
    }
    let message = app.launch.message.as_ref()?;
    Some(if message.warning {
        Line::styled(fit(&format!("Warning: {}", message.text), room), red)
    } else {
        Line::styled(fit(&message.text, room), bold)
    })
}
