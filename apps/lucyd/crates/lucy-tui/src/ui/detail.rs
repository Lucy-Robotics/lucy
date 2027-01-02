use lucyd_proto::{DepNode, UnitDetail};
use ratatui::layout::Rect;
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, Paragraph, Wrap};
use ratatui::Frame;

use super::glyph;
use crate::app::App;

pub fn draw_detail(frame: &mut Frame, area: Rect, app: &App) {
    let lines = match &app.detail {
        Some(detail) => detail_lines(detail, area.height as usize),
        None => vec![Line::styled(
            "select a unit",
            Style::new().fg(Color::DarkGray),
        )],
    };
    let paragraph = Paragraph::new(lines)
        .block(Block::bordered().title(" Unit  (d: dependencies) "))
        .wrap(Wrap { trim: false });
    frame.render_widget(paragraph, area);
}

pub fn draw_dependencies(frame: &mut Frame, area: Rect, app: &App) {
    let mut lines = Vec::new();
    match &app.tree {
        Some(root) => node_lines(root, "", true, true, &mut lines),
        None => lines.push(Line::styled(
            "select a unit",
            Style::new().fg(Color::DarkGray),
        )),
    }
    let paragraph =
        Paragraph::new(lines).block(Block::bordered().title(" Dependencies  (d: unit) "));
    frame.render_widget(paragraph, area);
}

fn detail_lines(detail: &UnitDetail, height: usize) -> Vec<Line<'static>> {
    let summary = &detail.summary;
    let state = if summary.template {
        "template".to_string()
    } else {
        summary.state.to_string()
    };
    let mut lines = vec![Line::from(vec![
        glyph::unit(summary),
        Span::styled(
            format!(" {}", summary.name),
            Style::new().add_modifier(Modifier::BOLD),
        ),
        Span::raw(format!("  {}  {state}", summary.kind)),
    ])];
    if let Some(description) = &summary.description {
        lines.push(Line::raw(description.clone()));
    }
    lines.push(Line::raw(""));
    field(&mut lines, "exec", &detail.exec.join(" "));
    field(&mut lines, "cwd", detail.cwd.as_deref().unwrap_or_default());
    field(
        &mut lines,
        "pid",
        &detail.pid.map(|pid| pid.to_string()).unwrap_or_default(),
    );
    field(
        &mut lines,
        "exit code",
        &detail
            .exit_code
            .map(|code| code.to_string())
            .unwrap_or_default(),
    );
    field(
        &mut lines,
        "reason",
        detail.reason.as_deref().unwrap_or_default(),
    );
    if let Some(timer) = &detail.timer {
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_millis() as u64);
        for (label, value) in timer.fields(now) {
            field(&mut lines, label, &value);
        }
    }
    let deps = &detail.dependencies;
    for (label, names) in [
        ("requires", &deps.requires),
        ("wants", &deps.wants),
        ("after", &deps.after),
        ("before", &deps.before),
        ("required by", &deps.required_by),
        ("wanted by", &deps.wanted_by),
    ] {
        field(&mut lines, label, &names.join(", "));
    }
    lines.push(Line::raw(""));
    let room = height.saturating_sub(lines.len() + 2);
    let printed = detail.printed();
    let skip = printed.len().saturating_sub(room);
    lines.extend(
        printed[skip..]
            .iter()
            .map(|line| Line::styled(line.to_string(), Style::new().fg(Color::Gray))),
    );
    lines
}

fn field(lines: &mut Vec<Line<'static>>, label: &str, value: &str) {
    if value.is_empty() {
        return;
    }
    lines.push(Line::from(vec![
        Span::styled(format!("{label:<12}"), Style::new().fg(Color::DarkGray)),
        Span::raw(value.to_string()),
    ]));
}

fn node_lines(
    node: &DepNode,
    prefix: &str,
    last: bool,
    root: bool,
    lines: &mut Vec<Line<'static>>,
) {
    let branch = match (root, last) {
        (true, _) => "",
        (false, true) => "└─ ",
        (false, false) => "├─ ",
    };
    let relation = node
        .relation
        .map(|relation| format!("  {relation}"))
        .unwrap_or_default();
    let repeated = if node.repeated { " …" } else { "" };
    lines.push(Line::from(vec![
        Span::raw(format!("{prefix}{branch}")),
        glyph::state(node.state),
        Span::raw(format!(" {}{repeated}", node.name)),
        Span::styled(relation, Style::new().fg(Color::DarkGray)),
    ]));
    let child_prefix = match (root, last) {
        (true, _) => String::new(),
        (false, true) => format!("{prefix}   "),
        (false, false) => format!("{prefix}│  "),
    };
    for (index, child) in node.children.iter().enumerate() {
        node_lines(
            child,
            &child_prefix,
            index + 1 == node.children.len(),
            false,
            lines,
        );
    }
}
