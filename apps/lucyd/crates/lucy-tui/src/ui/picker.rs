use ratatui::layout::{Constraint, Flex, Layout, Rect};
use ratatui::style::{Modifier, Style};
use ratatui::widgets::{Block, Clear, List, ListState};
use ratatui::Frame;

use crate::app::Picker;

pub fn draw(frame: &mut Frame, area: Rect, picker: &Picker) {
    let height = picker.choices.len() as u16 + 2;
    let [row] = Layout::vertical([Constraint::Length(height)])
        .flex(Flex::Center)
        .areas(area);
    let [popup] = Layout::horizontal([Constraint::Percentage(50)])
        .flex(Flex::Center)
        .areas(row);
    let list = List::new(picker.choices.clone())
        .block(Block::bordered().title(format!(" Start {}<robot> ", picker.template)))
        .highlight_style(Style::new().add_modifier(Modifier::REVERSED));
    let mut state = ListState::default().with_selected(Some(picker.cursor));
    frame.render_widget(Clear, popup);
    frame.render_stateful_widget(list, popup, &mut state);
}
