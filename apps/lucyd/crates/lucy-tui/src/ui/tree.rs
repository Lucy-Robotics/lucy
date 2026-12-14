use ratatui::layout::Rect;
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, List, ListItem, ListState};
use ratatui::Frame;

use super::glyph;
use crate::app::App;
use crate::rows::Row;

pub fn draw(frame: &mut Frame, area: Rect, app: &App) {
    let items: Vec<ListItem> = app
        .rows()
        .iter()
        .map(|row| ListItem::new(line(row)))
        .collect();
    let list = List::new(items)
        .block(Block::bordered().title(" Modules "))
        .highlight_style(Style::new().add_modifier(Modifier::REVERSED));
    let mut state = ListState::default().with_selected(Some(app.cursor));
    frame.render_stateful_widget(list, area, &mut state);
}

fn line(row: &Row) -> Line<'static> {
    match row {
        Row::Module { module, expanded } => {
            let marker = match (module.units.is_empty(), expanded) {
                (true, _) => "  ",
                (false, true) => "▾ ",
                (false, false) => "▸ ",
            };
            let style = if module.units.is_empty() {
                Style::new().fg(Color::DarkGray)
            } else {
                Style::new().add_modifier(Modifier::BOLD)
            };
            Line::from(vec![
                Span::raw(marker),
                Span::styled(module.id.clone(), style),
                Span::styled(
                    format!("  {}", module.module_type),
                    Style::new().fg(Color::DarkGray),
                ),
            ])
        }
        Row::Unit { unit } => {
            let indent = if unit.instance_of.is_some() {
                "      "
            } else {
                "    "
            };
            let short = unit
                .name
                .split_once('.')
                .map_or(unit.name.as_str(), |(_, rest)| rest);
            let job = unit.job.map(|job| format!(" [{job}]")).unwrap_or_default();
            Line::from(vec![
                Span::raw(indent),
                glyph::unit(unit),
                Span::raw(format!(" {short}")),
                Span::styled(
                    format!("  {}{job}", unit.kind),
                    Style::new().fg(Color::DarkGray),
                ),
            ])
        }
    }
}
