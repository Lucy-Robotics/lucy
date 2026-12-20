use ratatui::layout::{Constraint, Layout, Rect};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, HighlightSpacing, List, ListItem, ListState, Paragraph};
use ratatui::Frame;

use super::glyph;
use lucyd_proto::UnitSummary;

use crate::app::App;
use crate::launch::{short_name, Focus, Section, PANEL_UNIT, PANEL_URL};

pub fn draw(frame: &mut Frame, area: Rect, app: &App) {
    let sections = app.sections();
    let (beside, below): (Vec<&Section>, Vec<&Section>) =
        sections.iter().partition(|section| section.takes_robot);
    let below_height: u16 = below.iter().map(|section| height(section)).sum();
    let [selection, top, bottom, running] = Layout::vertical([
        Constraint::Length(3),
        Constraint::Min(4),
        Constraint::Length(below_height),
        Constraint::Length(running_height(app)),
    ])
    .areas(area);
    let [robots, backends] =
        Layout::horizontal([Constraint::Percentage(35), Constraint::Percentage(65)]).areas(top);
    draw_selection(frame, selection, app);
    draw_robots(frame, robots, app);
    if sections.is_empty() {
        let reason = if app.modules.is_empty() {
            Line::raw("")
        } else {
            Line::styled(app.no_launch_reason(), Style::new().fg(Color::Yellow))
        };
        let focused = app.focus == Focus::Sections;
        frame.render_widget(
            Paragraph::new(reason).block(block("Launch".into(), focused)),
            backends,
        );
    } else {
        let first = draw_stack(frame, backends, app, &beside, 0);
        draw_stack(frame, bottom, app, &below, first);
    }
    draw_running(frame, running, app);
}

fn block(title: String, focused: bool) -> Block<'static> {
    let style = if focused {
        Style::new().fg(Color::Cyan)
    } else {
        Style::new()
    };
    Block::bordered()
        .title(format!(" {title} "))
        .border_style(style)
}

fn list<'a>(items: Vec<ListItem<'a>>, block: Block<'a>, focused: bool) -> List<'a> {
    let style = if focused {
        Style::new().add_modifier(Modifier::REVERSED)
    } else {
        Style::new().add_modifier(Modifier::BOLD)
    };
    List::new(items)
        .block(block)
        .highlight_style(style)
        .highlight_symbol("▶ ")
        .highlight_spacing(HighlightSpacing::Always)
}

fn draw_selection(frame: &mut Frame, area: Rect, app: &App) {
    let dim = Style::new().fg(Color::DarkGray);
    let bold = Style::new().add_modifier(Modifier::BOLD);
    let robot = app.selected_robot();
    let item = app.selected_item();
    let unit = item.and_then(|item| app.launch_unit(item));
    let mut spans = vec![
        Span::styled("robot ", dim),
        Span::styled(robot.unwrap_or("none"), bold),
    ];
    if let Some(item) = item {
        let label = if item.template { "on " } else { "tool " };
        spans.push(Span::styled(format!("   {label}"), dim));
        spans.push(Span::styled(short_name(item), bold));
    }
    if let Some(unit) = &unit {
        let state = app.unit(unit).map_or(Span::raw(" "), glyph::unit);
        spans.extend([
            Span::styled("   s starts ", dim),
            state,
            Span::raw(format!(" {unit}")),
        ]);
    }
    let others: Vec<&str> = robot
        .map(|robot| app.instance_units(robot))
        .unwrap_or_default()
        .into_iter()
        .filter(|running| unit.as_deref() != Some(running.name.as_str()))
        .map(short_name)
        .collect();
    if let (Some(robot), false) = (robot, others.is_empty()) {
        spans.push(Span::styled(
            format!("   ({robot} already runs on {})", others.join(", ")),
            Style::new().fg(Color::Yellow),
        ));
    }
    frame.render_widget(
        Paragraph::new(Line::from(spans)).block(Block::bordered().title(" Selection ")),
        area,
    );
}

fn draw_robots(frame: &mut Frame, area: Rect, app: &App) {
    let dim = Style::new().fg(Color::DarkGray);
    let robots = app.robots();
    let items: Vec<ListItem> = robots
        .iter()
        .map(|robot| {
            let running = app.instance_units(robot);
            let mut spans = vec![
                running
                    .first()
                    .map_or(Span::raw(" "), |unit| glyph::unit(unit)),
                Span::raw(format!(" {robot}")),
            ];
            if !running.is_empty() {
                let backends: Vec<&str> = running.iter().map(|unit| short_name(unit)).collect();
                spans.push(Span::styled(format!("  on {}", backends.join(", ")), dim));
            }
            ListItem::new(Line::from(spans))
        })
        .collect();
    let focused = app.focus == Focus::Robots;
    let types: Vec<&str> = app.arg_types().into_iter().collect();
    let title = if types.is_empty() {
        "1. Pick an argument".to_string()
    } else {
        format!("1. Pick a {}", types.join(" / "))
    };
    let selected = (!robots.is_empty()).then_some(app.robot_cursor);
    frame.render_stateful_widget(
        list(items, block(title, focused), focused),
        area,
        &mut ListState::default().with_selected(selected),
    );
}

fn height(section: &Section) -> u16 {
    section.units.len() as u16 + 2
}

fn draw_stack(
    frame: &mut Frame,
    area: Rect,
    app: &App,
    sections: &[&Section],
    first: usize,
) -> usize {
    let focused = app.focus == Focus::Sections;
    let mut constraints: Vec<Constraint> = sections
        .iter()
        .map(|section| Constraint::Length(height(section)))
        .collect();
    constraints.push(Constraint::Min(0));
    let areas = Layout::vertical(constraints).split(area);
    let mut first = first;
    for (section, area) in sections.iter().zip(areas.iter()) {
        let items: Vec<ListItem> = section.units.iter().map(|unit| item(app, unit)).collect();
        let selected = app
            .item_cursor
            .checked_sub(first)
            .filter(|position| *position < section.units.len());
        let title = match (section.takes_robot, app.selected_robot()) {
            (true, Some(robot)) => format!("2. {}: start {robot} on", section.tag),
            (true, None) => format!("2. {}: start on", section.tag),
            (false, _) => format!("{}: shared by every robot", section.tag),
        };
        frame.render_stateful_widget(
            list(items, block(title, focused && selected.is_some()), focused),
            *area,
            &mut ListState::default().with_selected(selected),
        );
        first += section.units.len();
    }
    first
}

fn item<'a>(app: &App, unit: &'a UnitSummary) -> ListItem<'a> {
    let state = app
        .launch_unit(unit)
        .and_then(|name| app.unit(&name))
        .map_or(Span::raw(" "), glyph::unit);
    let name = if unit.template {
        short_name(unit)
    } else {
        unit.name.as_str()
    };
    let description = unit.description.clone().unwrap_or_default();
    ListItem::new(Line::from(vec![
        state,
        Span::raw(format!(" {name:<18} ")),
        Span::styled(description, Style::new().fg(Color::DarkGray)),
    ]))
}

fn running_height(app: &App) -> u16 {
    app.instances.len().max(1) as u16 + 3
}

fn draw_running(frame: &mut Frame, area: Rect, app: &App) {
    let dim = Style::new().fg(Color::DarkGray);
    let mut lines: Vec<Line> = Vec::new();
    if app.instances.is_empty() {
        lines.push(Line::styled("no instance runs", dim));
    }
    for instance in &app.instances {
        let units = app.instance_units(&instance.instance);
        let mut spans = vec![
            units
                .first()
                .map_or(Span::raw(" "), |unit| glyph::unit(unit)),
            Span::raw(format!(" {}", instance.instance)),
        ];
        if !units.is_empty() {
            let names: Vec<&str> = units.iter().map(|unit| unit.name.as_str()).collect();
            spans.push(Span::styled(format!("  {}", names.join(", ")), dim));
        }
        if let Some(arg) = instance
            .arg
            .as_ref()
            .filter(|arg| **arg != instance.instance)
        {
            spans.push(Span::styled(format!("  arg {arg}"), dim));
        }
        let ports: Vec<String> = instance
            .ports
            .iter()
            .map(|port| format!("{} :{}", port.unit, port.port))
            .collect();
        if !ports.is_empty() {
            spans.push(Span::styled(format!("  {}", ports.join(", ")), dim));
        }
        lines.push(Line::from(spans));
    }
    let panel = app.unit(PANEL_UNIT);
    lines.push(Line::from(vec![
        panel.map_or(Span::raw(" "), glyph::unit),
        Span::raw(" control panel "),
        Span::styled(PANEL_URL, Style::new().fg(Color::Cyan)),
    ]));
    frame.render_widget(
        Paragraph::new(lines).block(Block::bordered().title(" Running ")),
        area,
    );
}
