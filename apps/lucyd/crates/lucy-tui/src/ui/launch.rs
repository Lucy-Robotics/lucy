use ratatui::layout::{Constraint, Rect};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, Clear, Paragraph};
use ratatui::Frame;

use super::fit;
use super::footer::{keys_line, Keys};
use crate::app::App;
use crate::catalog::{unit_label, Section, PANEL_UNIT};
use crate::launch::{Page, Row, Status};

const MIN_WIDTH: u16 = 40;
const PLAIN: Style = Style::new();
const DIM: Style = PLAIN.add_modifier(Modifier::DIM);
const BOLD: Style = PLAIN.add_modifier(Modifier::BOLD);
const YELLOW: Style = PLAIN.fg(Color::Yellow);
const RED: Style = PLAIN.fg(Color::Red);
const CYAN: Style = PLAIN.fg(Color::Cyan);
const GREEN: Style = PLAIN.fg(Color::Green);
const BAR: Color = Color::Indexed(236);
const BAR_TEXT: Color = Color::Indexed(252);

const QUIT_BOX: [&str; 5] = [
    "Quit Lucy?",
    "",
    "Stops every Lucy process",
    "and closes the launcher.",
    "",
];
const QUIT_KEYS: Keys = &[("Q/X", "Quit"), ("Esc/N", "Cancel")];

pub fn draw(frame: &mut Frame, area: Rect, app: &App) -> bool {
    let needed = app.min_height();
    if (area.height as usize) < needed || area.width < MIN_WIDTH {
        draw_too_small(frame, area, needed);
        return false;
    }
    let mut y = area.y;
    for (index, row) in app.launch_rows().iter().enumerate() {
        if matches!(row, Row::Section(_)) && index > 0 {
            y += 1;
        }
        let line = row_line(app, row, index == app.launch.cursor, area.width as usize);
        frame.render_widget(
            line,
            Rect {
                y,
                height: 1,
                ..area
            },
        );
        y += 1;
    }
    true
}

fn draw_too_small(frame: &mut Frame, area: Rect, needed: usize) {
    let lines = [
        ("Please increase terminal size".to_string(), BOLD),
        (format!("({MIN_WIDTH}x{} required)", needed + 1), DIM),
    ];
    let top = area.y + (area.height / 2).saturating_sub(1);
    for (y, (text, style)) in (top..area.bottom()).zip(lines) {
        frame.render_widget(
            Line::styled(text, style).centered(),
            Rect {
                y,
                height: 1,
                ..area
            },
        );
    }
}

pub fn draw_quit_box(frame: &mut Frame, area: Rect) {
    let keys = keys_line(QUIT_KEYS);
    let inner = QUIT_BOX.iter().map(|line| line.len()).chain([keys.width()]);
    let width = inner.max().unwrap_or(0) as u16 + 6;
    let popup = area.centered(
        Constraint::Length(width),
        Constraint::Length(QUIT_BOX.len() as u16 + 3),
    );
    let mut lines: Vec<Line> = QUIT_BOX.map(Line::raw).into();
    lines[0] = Line::styled(QUIT_BOX[0], RED.add_modifier(Modifier::BOLD));
    lines.push(keys);
    frame.render_widget(Clear, popup);
    frame.render_widget(
        Paragraph::new(lines)
            .centered()
            .block(Block::bordered().border_style(BOLD)),
        popup,
    );
}

struct Writer {
    spans: Vec<Span<'static>>,
    room: usize,
    lit: bool,
}

impl Writer {
    fn lead(&mut self, text: impl Into<String>, style: Style) {
        let text = text.into();
        self.room = self.room.saturating_sub(text.chars().count());
        self.spans.push(Span::styled(text, style));
    }

    fn push(&mut self, text: &str, style: Style) {
        let style = if self.lit {
            style.bg(BAR).fg(style.fg.unwrap_or(BAR_TEXT))
        } else {
            style
        };
        let text = fit(text, self.room);
        self.lead(text, style);
    }
}

fn row_line(app: &App, row: &Row, current: bool, width: usize) -> Line<'static> {
    let mut line = Writer {
        spans: vec![],
        room: width - 1,
        lit: current,
    };
    let pointer = if current { "> " } else { "  " };
    if !matches!(row, Row::Section(_)) {
        line.lead("    ", PLAIN);
    }
    line.lead(pointer, PLAIN);
    match row {
        Row::Section(section) => section_row(app, *section, &mut line),
        Row::Link(link) => {
            line.lead(" ", PLAIN);
            let italic = PLAIN.add_modifier(Modifier::ITALIC);
            line.push(&format!("↗  {}", link.name), italic);
            match app.link_feedback(*link) {
                Some(true) => line.push(" opened", GREEN),
                Some(false) => line.push(" can't open", RED),
                None => {}
            }
        }
        Row::Headless => {
            line.lead("  ", PLAIN);
            choice_row(app, row, &mut line);
        }
        Row::Unit(_) | Row::Robot(_) => choice_row(app, row, &mut line),
    }
    Line::from(line.spans)
}

fn section_row(app: &App, section: Section, line: &mut Writer) {
    let color = match section {
        Section::Backend | Section::Robot => YELLOW,
        Section::Interfaces | Section::Tools => CYAN,
    };
    line.push(section.title(), color.add_modifier(Modifier::BOLD));
    if !app.launch.folded.contains(&section) {
        return;
    }
    let on: Vec<&str> = app
        .section_items(section)
        .iter()
        .filter(|row| **row != Row::Headless && app.is_checked(row))
        .map(|row| label(app, row))
        .collect();
    if !on.is_empty() {
        line.push(&format!("  {}", on.join(", ")), DIM);
    }
}

fn label<'a>(app: &'a App, row: &Row<'a>) -> &'a str {
    match row {
        Row::Unit(unit) => unit_label(&unit.name),
        Row::Robot(robot) => app.robot_label(robot),
        Row::Section(section) => section.title(),
        Row::Link(link) => link.name,
        Row::Headless => "Headless",
    }
}

fn choice_row(app: &App, row: &Row, line: &mut Writer) {
    let style = if app.is_dimmed(row) { DIM } else { PLAIN };
    let mark = if app.is_checked(row) { "[x] " } else { "[ ] " };
    line.lead(mark, style);
    let status = app.row_status(row);
    let (text, color) = match status {
        Some(Status::Running) => (" [RUNNING]", GREEN),
        Some(Status::Loading) => (" [LOADING]", YELLOW),
        Some(Status::Stopping) => (" [STOPPING]", YELLOW),
        Some(Status::Calibration) => (" [CALIBRATION]", YELLOW.add_modifier(Modifier::BOLD)),
        Some(Status::Failed) => (" [FAILED]", RED.add_modifier(Modifier::BOLD)),
        None => ("", PLAIN),
    };
    let room = line.room.saturating_sub(text.len());
    line.push(&fit(label(app, row), room), style);
    line.push(text, color);
    if let Some(stage) = app.stage_hint(row) {
        line.push(&format!(" {stage}"), DIM);
    }
    let is_panel = matches!(row, Row::Unit(unit) if unit.name == PANEL_UNIT);
    if is_panel && status == Some(Status::Running) {
        let mut urls = vec![app.page_url(Page::Panel)];
        urls.extend(app.launch.panel_network_urls.iter().map(String::as_str));
        line.push(&format!(" ({})", urls.join("  ")), CYAN);
    }
}
